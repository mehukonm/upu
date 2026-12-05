# ==============================================================================
# _autoplay.py - Autoplay (bina yt-dlp ke)
# ==============================================================================
# Autoplay ON ho to queue khatam hote hi agla gaana apne aap aata hai.
# Saare rules (user ke gaane jaisa type/artist/country, koi gaana dobara nahi) aur
# gaana dhoondhna core/youtube.py ke _autoplay_pick() me hai (dimaag: helpers/_taste.py):
#   - gaana dhoondhna : py_yt (wahi jo /play use karta hai)
#   - gaana bajana    : aapki ShrutiBots API (yt.download)
# Is file me yt-dlp bilkul nahi hai. Ye sirf ek chhota sa darwaza hai jise
# call_manager.py aur /sr bulate hain.
# ==============================================================================


class Autoplay:
    async def next_track(self, chat_id: int, last=None):
        """Agla gaana (Track) ya None. last = jo gaana abhi khatam hua."""
        from IstkharMusic import yt

        return await yt._autoplay_pick(
            chat_id,
            0,
            exclude_id=getattr(last, "id", None),
            last_title=getattr(last, "title", None),
            last_artist=getattr(last, "channel_name", None),
            video=bool(getattr(last, "video", False)),
            last_user=getattr(last, "user", None),
        )

    def current_lang(self, chat_id: int) -> str:
        from IstkharMusic import yt

        return yt._autoplay_lang(chat_id)

    def reset(self, chat_id: int) -> None:
        """Is group ki autoplay yaaddasht saaf (jaise /sr ke test ke baad)."""
        from IstkharMusic import yt

        for store in ("_autoplay_history", "_autoplay_keys", "_autoplay_artists", "_autoplay_pos", "_autoplay_seeds"):
            getattr(yt, store, {}).pop(chat_id, None)


autoplay = Autoplay()
