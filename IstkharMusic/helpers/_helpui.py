# ==============================================================================
# _helpui.py - /help Command Index content
# ==============================================================================
# Sirf TEXT yahan hai (index + har section ke commands). Buttons _inline.py me.
# Naya section jodna ho: SECTIONS me ek entry + INDEX_PAGES ke kisi page me uska key.
# ==============================================================================

_SMALL = dict(zip(
    "abcdefghijklmnopqrstuvwxyz",
    "Abcdefghijklmnopqrstuvwxyz",
))


def sc(text: str) -> str:
    """Small-caps style text (reference bot jaisa look)."""
    return "".join(_SMALL.get(c, _SMALL.get(c.lower(), c)) if c.isalpha() and c.isascii() else c for c in text)


# ---- /help index screen ------------------------------------------------------
INDEX_TITLE = "⌘ COMMAND INDEX"
INDEX_SUB = "Playback tools, group controls, and bot information"
INDEX_NOTE = "Choose a section below to open its command guide"


def index_text() -> str:
    return (
        f"<b>{INDEX_TITLE}</b>\n"
        f"<i>{INDEX_SUB}</i>\n\n"
        f"<blockquote>{INDEX_NOTE}</blockquote>"
    )


# Button rows on the index (key, label) - 2 pages (NEXT / PREV buttons se badalte hain)
INDEX_PAGES = [
    [   # page 1: roz ke commands
        [("play", "Play"), ("queue", "Queue"), ("loop", "Loop")],
        [("admin", "Admin"), ("auth", "Auth"), ("delete", "Delete")],
        [("seek", "Seek"), ("autoplay", "Autoplay"), ("cplay", "C-Play")],
        [("ping", "Ping"), ("stats", "Stats"), ("sudo", "Sudo")],
    ],
    [   # page 2: khaas features
        [("karaoke", "Karaoke"), ("studio", "Studio")],
        [("game", "Music Game"), ("radio", "Radio"), ("stage", "Stage")],
        [("assistant", "Assistant"), ("blacklist", "Blacklist")],
        [("vcspeaking", "🎙️ VC Speaking")],
    ],
]
# purana naam (baaki code ke liye): saare buttons ek saath
INDEX_LAYOUT = [row for page in INDEX_PAGES for row in page]
# kaun sa section kis page par hai (section se BACK dabane par usi page par lautna)
SECTION_PAGE = {key: n for n, page in enumerate(INDEX_PAGES, 1) for row in page for key, _ in row}

# ---- sections ----------------------------------------------------------------
# Har section: title, intro (optional), blocks = [ [(cmd, args, desc), ...], ... ]
# Har inner list ek paragraph jaisa hai (blank line se alag hota hai).
SECTIONS = {
    "play": {
        "title": "PLAY COMMANDS",
        "intro": "Play music or video in the voice chat. Song name, YouTube link, Spotify link or Apple Music link all work.",
        "blocks": [
            [("play", "[song name / link / reply]", "plays audio in the voice chat."),
             ("vplay", "[song name / link / reply]", "plays video in the voice chat.")],
            [("playforce", "", "stops the ongoing stream and plays the requested audio."),
             ("vplayforce", "", "stops the ongoing stream and plays the requested video.")],
        ],
    },
    "queue": {
        "title": "QUEUE COMMANDS",
        "blocks": [
            [("queue", "", "shows the queued tracks."),
             ("skip", "", "skips to the next track."),
             ("stop", "", "stops the stream and clears the queue.")],
            [("pause", "", "pauses the stream."),
             ("resume", "", "resumes the stream.")],
        ],
    },
    "loop": {
        "title": "LOOP COMMANDS",
        "blocks": [
            [("loop", "", "shows the current loop mode."),
             ("loop", "disable", "turns loop off."),
             ("loop", "single", "repeats the current track."),
             ("loop", "queue", "repeats the whole queue.")],
        ],
    },
    "seek": {
        "title": "SEEK COMMANDS",
        "blocks": [
            [("seek", "[seconds / mm:ss]", "jumps forward by the given time."),
             ("seekforward", "[seconds / mm:ss]", "same as /seek."),
             ("seekback", "[seconds / mm:ss]", "jumps backward by the given time.")],
        ],
        "footer": "EXAMPLE: <code>/seek 30</code> or <code>/seekback 1:00</code> (minimum 10 seconds)",
    },
    "admin": {
        "title": "ADMIN COMMANDS",
        "intro": "Chat admins, the owner and authorized users can control the stream.",
        "blocks": [
            [("pause", "", "pauses the ongoing stream."),
             ("resume", "", "resumes the paused stream."),
             ("skip", "", "skips the current stream."),
             ("stop", "", "stops the ongoing stream.")],
            [("reload", "", "reloads the admin cache."),
             ("admins", "", "mentions the group admins."),
             ("bots", "", "shows all bots in the group."),
             ("lang", "", "changes the language of the bot."),
             ("settings", "", "opens the group play settings.")],
        ],
    },
    "auth": {
        "title": "AUTH COMMANDS",
        "intro": "Authorized users can control the ongoing stream without being an admin.",
        "blocks": [
            [("auth", "[reply / user]", "adds a user to the authorized list."),
             ("unauth", "[reply / user]", "removes a user from the authorized list."),
             ("authlist", "", "shows the authorized users.")],
        ],
    },
    "delete": {
        "title": "DELETE COMMANDS",
        "intro": "Your command messages are removed automatically so the chat stays clean.",
        "blocks": [
            [("delete", "[reply]", "deletes the replied bot message (admins only).")],
        ],
    },
    "assistant": {
        "title": "ASSISTANT COMMANDS",
        "intro": "The assistant account joins the voice chat and streams the audio.",
        "blocks": [
            [("assistant", "", "shows which assistant serves this chat."),
             ("assistant", "change", "switches this chat to another assistant (admins only).")],
            [("assistantjoin", "", "adds this chat's assistant to the group (group owner & admins only)."),
             ("assistantleave", "", "makes this chat's assistant leave the group (group owner & admins only).")],
        ],
    },
    "autoplay": {
        "title": "AUTOPLAY",
        "intro": "When on, songs keep playing without a break. It follows what you play: same artist, similar artists, language/country and genre (phonk, lofi, rap, sufi...). No song repeats.",
        "blocks": [
            [("autoplay", "[on / off]", "turns autoplay on or off for this chat.")],
        ],
        "footer": "You can also toggle it with the Autoplay button on the Now Playing message.",
    },
    "game": {
        "title": "🎮 MUSIC GAME",
        "intro": "Guess the song! The assistant plays a 4 second clip from the most replayed part of a popular song in the voice chat. Everyone in the group can play.",
        "blocks": [
            [("", "", "<b>RULES</b>"),
             ("", "", "1. Join the voice chat and listen to the 4 second clip."),
             ("", "", "2. Type the song name in the group chat."),
             ("", "", "3. The first correct answer gets 1 point."),
             ("", "", "4. A hint comes after 15 seconds. Each round lasts 30 seconds."),
             ("", "", "5. Small spelling mistakes are fine."),
             ("", "", "6. Starting a game stops the current song and clears the queue. Music commands stay paused until the game ends.")],
            [("musicgame", "[rounds]", "starts the game, 3 to 20 rounds, default 10 (group owner, admins & sudo only)."),
             ("stopgame", "", "stops the game and shows the results (group owner, admins & sudo only).")],
            [("gametop", "", "shows this group's all-time leaderboard (everyone).")],
        ],
        "footer": "EXAMPLE: <code>/musicgame 5</code>",
    },
    "radio": {
        "title": "📻 RADIO",
        "intro": "Non-stop live radio, just like a real FM station. Every group on a station hears the same song at the same time. Join in the middle and you hear it from where everyone else is.",
        "blocks": [
            [("", "", "<b>STATIONS</b>"),
             ("", "", "🔥 Bollywood Hits • 📼 90s Gold • 💞 Romantic • 🎙 Arijit Special"),
             ("", "", "💔 Sad & Broken • 🪷 Bengali • 🥁 Punjabi • 🎞 Old Classics")],
            [("radio", "", "opens the station list. Tap a station to start it (group owner, admins & sudo only)."),
             ("stopradio", "", "stops the radio in this group (group owner, admins & sudo only).")],
            [("", "", "<b>RULES</b>"),
             ("", "", "1. Starting the radio stops the current song and clears the queue."),
             ("", "", "2. A Now On Air message comes with every new song."),
             ("", "", "3. <b>/play</b> adds your song to the queue. It plays after the current radio song ends."),
             ("", "", "4. When your queue ends, the radio comes back by itself."),
             ("", "", "5. <b>/end</b> and <b>/stop</b> don't stop the radio. Only <b>/stopradio</b> does.")],
        ],
        "footer": "Run /radio again to switch to another station.",
    },
    "stage": {
        "title": "🎤 STAGE",
        "intro": "A singing stage for your voice chat. Singers sing one by one; the bot keeps the order and time.",
        "blocks": [
            [("", "", "<b>RULES</b>"),
             ("", "", "1. Admins add singers: reply <b>/join</b> to their message."),
             ("", "", "2. Each singer gets 5 minutes."),
             ("", "", "3. Not in the voice chat within 5 seconds of your turn? You move to the end."),
             ("", "", "4. Miss your turn twice and you are removed."),
             ("", "", "5. Leave the voice chat during your turn and it ends."),
             ("", "", "6. Voice chat ended? The stage pauses and resumes with the time left."),
             ("", "", "7. Mic or network trouble, or can't come today? Say it in the chat.")],
            [("stage", "", "opens the stage."),
             ("join", "[reply]", "adds the replied user to the list."),
             ("nextsinger", "", "ends the current turn."),
             ("endstage", "", "closes the stage and clears the list.")],
            [("stagelist", "", "shows who is singing and who is next (everyone).")],
        ],
        "footer": "Stage, join, nextsinger, endstage: group owner, admins & sudo.",
    },
    "vcspeaking": {
        "title": "🎙️ VC SPEAKING",
        "intro": "Turn your group chat messages into live voice! Anyone can type in the chat and the assistant reads it out loud in the voice chat.",
        "blocks": [
            [("joinvc", "", "connects the assistant to the voice chat and activates TTS mode (admins & owner only)."),
             ("leavevc", "", "disconnects the assistant and stops TTS mode (admins & owner only).")],
            [("", "", "<b>HOW IT WORKS</b>"),
             ("", "", "1. Start a voice chat in your group."),
             ("", "", "2. An admin sends <b>/joinvc</b> to bring the assistant in."),
             ("", "", "3. Type any text message in the group chat (Bengali or English)."),
             ("", "", "4. The bot automatically converts the text into speech and plays it in the voice chat.")],
            [("", "", "<b>NOTES</b>"),
             ("", "", "• Bot commands starting with <b>/</b> are ignored so they aren't read out loud."),
             ("", "", "• Works best for users who are in the voice chat without a mic.")],
        ],
        "footer": "EXAMPLE: Send <code>/joinvc</code> then type <code>Hello everyone!</code> in chat.",
    },
    "cplay": {
        "title": "CHANNEL PLAY COMMANDS",
        "intro": "You can stream audio/video in a channel.",
        "blocks": [
            [("cplay", "", "starts streaming the requested audio on the channel's voice chat."),
             ("cvplay", "", "starts streaming the requested video on the channel's voice chat.")],
            [("cplayforce", "", "stops the ongoing stream and plays the requested audio."),
             ("cvplayforce", "", "stops the ongoing stream and plays the requested video.")],
            [("channelplay", "[chat username or id] or [disable]",
              "connects a channel to this group so group commands stream in the channel.")],
        ],
    },
    "blacklist": {
        "title": "BLACKLIST & BLOCK",
        "intro": "[ONLY FOR SUDOERS] Restrict chats and users from using the bot.",
        "blocks": [
            [("blacklistchat", "[chat id]", "blacklists a chat from using the bot."),
             ("whitelistchat", "[chat id]", "whitelists the blacklisted chat."),
             ("blacklistedchat", "", "shows the list of blacklisted chats.")],
            [("block", "[username or reply]", "blocks the user from the bot."),
             ("unblock", "[username or reply]", "unblocks the blocked user."),
             ("blockedusers", "", "shows the list of blocked users.")],
        ],
    },
    "karaoke": {
        "title": "KARAOKE",
        "intro": "[ADMINS & OWNER] Plays a song as a voice-free instrumental with lyrics so the group can sing along. Works in groups only.",
        "blocks": [
            [("karaoke", "[song name / link]", "starts a karaoke track."),
             ("karaoke", "stop", "ends karaoke mode.")],
        ],
    },
    "studio": {
        "title": "KARAOKE STUDIO",
        "intro": "[ADMINS & OWNER] Opens the audio effects menu for the song that is playing. Works in groups only.",
        "blocks": [
            [("studio", "", "opens the menu: Reverb, Bass Boost, Echo, Vocal Boost, Treble, Nightcore, Slowed, 8D, Pitch, Reset.")],
        ],
    },
    "ping": {
        "title": "PING COMMANDS",
        "blocks": [
            [("start", "", "starts the bot."),
             ("help", "", "shows this command index."),
             ("ping", "", "shows ping and memory usage of the bot."),
             ("sudolist", "", "shows the sudo users of the bot.")],
        ],
    },
    "stats": {
        "title": "STATS COMMANDS",
        "blocks": [
            [("stats", "", "shows the bot's stats."),
             ("active", "", "shows the chats with a running stream.")],
        ],
    },
    "sudo": {
        "title": "SUDO COMMANDS",
        "intro": "[ONLY FOR SUDOERS]",
        "blocks": [
            [("ac", "", "shows the active calls count.")],
            [("broadcast", "[reply to message]", "sends the message to all DMs and all groups."),
             ("dmbroadcast", "[reply to message]", "sends the message to DMs only."),
             ("", "-copy", "removes the forwarded tag.")],
            [("leave", "", "makes the bot and assistant leave the current chat."),
             ("leaveall", "", "makes all assistants leave inactive chats."),
             ("autoleave", "[on / off]", "assistant leaves the empty voice chat automatically.")],
            [("logs", "", "sends the log file."),
             ("logger", "[on / off]", "enables or disables the logger."),
             ("sr", "", "runs a live test of every feature and sends the report in the bot's DM.")],
            [("restart", "", "restarts the bot.")],
            [("addsudo", "", "adds a user to the sudo list."),
             ("rmsudo", "", "removes a user from the sudo list."),
             ("listsudo", "", "shows the sudo users.")],
            [("user", "", "shows how many users the bot has right now."),
             ("group", "", "shows in how many groups the bot is added."),
             ("vplaytoggle", "", "turns video play on or off globally.")],
        ],
        "footer": "EXAMPLE: <code>/broadcast -copy</code>",
    },
}


def section_text(key: str) -> str:
    sec = SECTIONS[key]
    out = [f"<u><b>{sec['title']}:</b></u>"]
    if sec.get("intro"):
        out.append(f"\n{sc(sec['intro'])}")
    paras = []
    for block in sec["blocks"]:
        lines = []
        for cmd, args, desc in block:
            head = f"/{cmd}" if cmd else ""
            if args:
                head = f"{head} {sc(args) if not args.startswith('-') else args}".strip()
            text = sc(desc) if "<" not in desc else desc
            lines.append(f"{head}: {text}" if head else text)
        paras.append("\n".join(lines))
    out.append("\n<blockquote>" + "\n\n".join(paras) + "</blockquote>")
    if sec.get("footer"):
        out.append(f"\n{sec['footer']}")
    return "\n".join(out)