"""Bot Telegram MaintiDoc (4.4) : réponses sourcées et validation humaine des tickets."""
from __future__ import annotations

import asyncio
import logging
import os
import tempfile
import time
from pathlib import Path

import yaml
from dotenv import load_dotenv
from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import (Application, CallbackQueryHandler, CommandHandler, ContextTypes,
                          MessageHandler, filters)

from maintidoc.agent import graph as G
from maintidoc.approval.flow import PendingStore
from maintidoc.generation.schemas import Answer
from maintidoc.generation.service import answer_question
from maintidoc.mcp_client.client import McpError, create_approved_ticket, request_approval
import truststore

truststore.inject_into_ssl()

load_dotenv()
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logging.getLogger("httpx").setLevel(logging.WARNING)  # httpx écrit le token dans les URLs
log = logging.getLogger("maintidoc.telegram")

MAX_QUESTION, MAX_IMAGES, MAX_PHOTO_BYTES, MIN_INTERVAL_S = 500, 2, 5_000_000, 3
GPU_LOCK = asyncio.Semaphore(1)  # une seule génération à la fois sur la carte
PENDING = PendingStore()
_last_request: dict[int, float] = {}


def load_config(path: str = "configs/users.yaml") -> tuple[dict[int, list[str]], dict[int, str]]:
    data = yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}
    users = {int(uid): list(groups) for uid, groups in (data.get("users") or {}).items()}
    tokens = {int(uid): str(tok) for uid, tok in (data.get("mcp_tokens") or {}).items()}
    return users, tokens


USERS, MCP_TOKENS = load_config()


def format_reply(ans: Answer) -> str:
    """Texte brut : le contenu des documents n'est jamais interprété (pas de parse_mode)."""
    parts = [ans.answer]
    if ans.status == "needs_clarification":
        if ans.uncertainties:
            parts.append("Ce qui manque :\n" + "\n".join(f"- {u}" for u in ans.uncertainties))
        if ans.clarification_question:
            parts.append(ans.clarification_question)
    elif ans.status == "abstained":
        if ans.uncertainties:
            parts.append("\n".join(f"- {u}" for u in ans.uncertainties))
    else:
        d = ans.proposed_action
        if d:
            parts.append("BROUILLON DE TICKET (non créé)\n"
                         f"Équipement : {d.equipment_id}\nTitre : {d.title}\n"
                         f"Description : {d.description}")
        if ans.citations:
            parts.append("Sources :\n" + "\n".join(
                f"- {c.document_id} · {f'p.{c.page}' if c.page else 'historique MCP'} · {c.element_id}"
                for c in ans.citations))
        if ans.uncertainties:
            parts.append("Limites :\n" + "\n".join(f"- {u}" for u in ans.uncertainties))
    return "\n\n".join(parts)[:3800]


async def require_access(update: Update) -> list[str] | None:
    uid = update.effective_user.id
    groups = USERS.get(uid)
    if not groups:
        log.warning("access_denied user=%s", uid)
        await update.message.reply_text(
            f"Accès non autorisé. Transmettez cet identifiant à l'administrateur : {uid}")
    return groups


async def handle(update: Update, context: ContextTypes.DEFAULT_TYPE, question: str,
                 groups: list[str], image_path: str | None = None) -> None:
    uid = update.effective_user.id
    now = time.monotonic()
    if now - _last_request.get(uid, 0.0) < MIN_INTERVAL_S:
        await update.message.reply_text("Merci de patienter quelques secondes entre deux demandes.")
        return
    _last_request[uid] = now

    if GPU_LOCK.locked():
        await update.message.reply_text("Une autre demande est en cours, la vôtre passe juste après.")
    await context.bot.send_chat_action(update.effective_chat.id, "typing")
    async with GPU_LOCK:
        try:
            ans, dbg = await asyncio.to_thread(
                answer_question, question[:MAX_QUESTION], groups, image_path,
                mcp_token=MCP_TOKENS.get(uid))
        except Exception:
            log.exception("answer_failed user=%s", uid)
            await update.message.reply_text("Une erreur interne est survenue : aucune réponse produite.")
            return
    # métadonnées seulement : jamais le contenu des questions ni des réponses
    log.info("answer user=%s status=%s seconds=%s attempts=%s model_calls=%s photo=%s mcp_calls=%s draft=%s",
             uid, ans.status, dbg["seconds"], dbg["attempts"], dbg["model_calls"], bool(image_path),
             dbg["mcp_calls"], ans.proposed_action is not None)

    draft, markup, extra = ans.proposed_action, None, ""
    if draft and MCP_TOKENS.get(uid):
        pid = PENDING.add(uid, draft)
        markup = InlineKeyboardMarkup([[InlineKeyboardButton("Approuver", callback_data=f"ok:{pid}"),
                                        InlineKeyboardButton("Refuser", callback_data=f"no:{pid}")]])
        extra = ("\n\nLe ticket sera créé exactement tel qu'affiché si vous appuyez sur Approuver. "
                 "Relisez le titre, la description et les sources.")
    elif draft:
        extra = "\n\nCe profil ne permet pas de créer de ticket : le brouillon reste informatif."
    await update.message.reply_text(format_reply(ans) + extra, reply_markup=markup)

    sent = 0
    for c in ans.citations:
        path = dbg["images"].get((c.document_id, c.page, c.element_id))
        if path and Path(path).exists() and sent < MAX_IMAGES:
            with open(path, "rb") as f:
                await update.message.reply_photo(f, caption=f"{c.element_id} · p.{c.page}")
            sent += 1


async def on_decision(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Clic sur Approuver / Refuser : seul l'utilisateur concerné, une seule fois."""
    q = update.callback_query
    action, _, pid = (q.data or "").partition(":")
    uid = q.from_user.id
    pending = PENDING.take(pid, uid)
    if pending is None:
        await q.answer("Ce brouillon n'est plus disponible (déjà traité, expiré ou réservé à un autre "
                       "utilisateur).", show_alert=True)
        return
    await q.answer()
    await q.edit_message_reply_markup(reply_markup=None)  # les boutons disparaissent : un seul clic

    if action == "no":
        log.info("ticket_decision user=%s action=refused", uid)
        await q.message.reply_text("Brouillon refusé : aucun ticket n'a été créé.")
        return

    d, token = pending.draft, MCP_TOKENS.get(uid)
    try:  # l'approbation est liée au contenu exact affiché, puis le ticket est créé avec ce jeton
        approval = await asyncio.to_thread(request_approval, d.equipment_id, d.title, d.description, token)
        result = await asyncio.to_thread(create_approved_ticket, d.equipment_id, d.title, d.description,
                                         approval, token)
    except McpError as e:
        log.warning("ticket_failed user=%s reason=%s", uid, e)
        await q.message.reply_text("Création impossible (droits insuffisants ou serveur indisponible). "
                                   "Aucun ticket n'a été créé. Refaites votre demande.")
        return
    log.info("ticket_decision user=%s action=approved ticket=%s status=%s",
             uid, result.get("ticket_id"), result.get("status"))
    label = "Ticket créé" if result.get("status") == "created" else "Ticket déjà créé"
    await q.message.reply_text(f"{label} : {result.get('ticket_id')}")


async def cmd_start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await update.message.reply_text(
        "MaintiDoc : aide documentaire de maintenance.\n"
        "Elle ne pilote aucun équipement, ne garantit aucun diagnostic et ne remplace ni les "
        "procédures de sécurité ni un technicien habilité.\n\n"
        "Posez une question, avec le code d'alarme si vous l'avez. Pour une photo, ajoutez votre "
        "question en légende. Pour un ticket : « Prépare un ticket pour l'alerte AL-01 » : il n'est "
        "créé qu'après votre approbation. /id affiche votre identifiant.")


async def cmd_id(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await update.message.reply_text(f"Votre identifiant Telegram : {update.effective_user.id}")


async def on_text(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    groups = await require_access(update)
    if groups:
        await handle(update, context, update.message.text.strip(), groups)


async def on_photo(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    groups = await require_access(update)
    if not groups:
        return
    caption = (update.message.caption or "").strip()
    if not caption:
        await update.message.reply_text(
            "Photo reçue. Ajoutez votre question en légende (ex. : « Que signifie ce voyant ? ») "
            "et le code d'alarme s'il est affiché.")
        return
    photo = update.message.photo[-1]
    if photo.file_size and photo.file_size > MAX_PHOTO_BYTES:
        await update.message.reply_text("Photo trop lourde (5 Mo maximum).")
        return
    tmp = tempfile.NamedTemporaryFile(suffix=".jpg", delete=False)
    tmp.close()
    try:  # la photo n'est conservée que le temps de la réponse
        await (await photo.get_file()).download_to_drive(tmp.name)
        await handle(update, context, caption, groups, image_path=tmp.name)
    finally:
        os.remove(tmp.name)


def main() -> None:
    app = Application.builder().token(os.environ["TELEGRAM_BOT_TOKEN"]).build()
    app.add_handler(CommandHandler("start", cmd_start))
    app.add_handler(CommandHandler("id", cmd_id))
    app.add_handler(CallbackQueryHandler(on_decision, pattern=r"^(ok|no):"))
    app.add_handler(MessageHandler(filters.PHOTO, on_photo))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, on_text))
    log.info("Préchargement des modèles (environ 1 minute)...")
    G.warmup()
    log.info("Bot prêt.")
    app.run_polling()


if __name__ == "__main__":
    main()