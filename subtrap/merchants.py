"""Clean up messy statement descriptions and know where to cancel."""
import re

# name -> (match words, cancel page). Contributions very welcome!
KNOWN = {
    "Netflix": (["netflix"], "https://www.netflix.com/cancelplan"),
    "Spotify": (["spotify"], "https://www.spotify.com/account/subscription/"),
    "Disney+": (["disney plus", "disneyplus", "disney+"], "https://www.disneyplus.com/account/subscription"),
    "Hulu": (["hulu"], "https://secure.hulu.com/account"),
    "Max": (["hbo max", "max.com", "hbomax"], "https://auth.max.com/subscription"),
    "Amazon Prime": (["amazon prime", "prime video", "amzn prime"], "https://www.amazon.com/mc/cancel"),
    "YouTube Premium": (["youtube premium", "google youtube", "youtubepremium"], "https://www.youtube.com/paid_memberships"),
    "Apple": (["apple.com/bill", "apple.com bill", "itunes"], "https://support.apple.com/en-us/118428"),
    "Google One": (["google one", "google storage"], "https://one.google.com/settings"),
    "Microsoft 365": (["microsoft 365", "msft", "microsoft*"], "https://account.microsoft.com/services"),
    "Adobe": (["adobe"], "https://account.adobe.com/plans"),
    "Dropbox": (["dropbox"], "https://www.dropbox.com/account/plan"),
    "ChatGPT": (["openai", "chatgpt"], "https://chatgpt.com/#settings/Subscription"),
    "Claude": (["anthropic", "claude.ai"], "https://claude.ai/settings/billing"),
    "Audible": (["audible"], "https://www.audible.com/account/overview"),
    "Peloton": (["peloton"], "https://members.onepeloton.com/preferences/subscriptions"),
    "Planet Fitness": (["planet fitness", "pf club"], None),
    "Duolingo": (["duolingo"], "https://www.duolingo.com/settings/subscription"),
    "Paramount+": (["paramount"], "https://www.paramountplus.com/account/"),
    "Peacock": (["peacock"], "https://www.peacocktv.com/account/plans"),
    "LinkedIn Premium": (["linkedin"], "https://www.linkedin.com/premium/manage/"),
    "Uber One": (["uber one"], "https://help.uber.com/riders/article/cancel-uber-one"),
    "DashPass": (["dashpass", "doordash dashpass"], "https://www.doordash.com/dashpass/manage"),
    "Canva": (["canva"], "https://www.canva.com/settings/billing-and-teams"),
    "Grammarly": (["grammarly"], "https://account.grammarly.com/subscription"),
    "NYTimes": (["nytimes", "new york times", "nyt "], "https://myaccount.nytimes.com/seg/subscription"),
    "Patreon": (["patreon"], "https://www.patreon.com/settings/memberships"),
    "iCloud": (["icloud"], "https://support.apple.com/en-us/118428"),
    "Xbox Game Pass": (["xbox", "game pass"], "https://account.microsoft.com/services"),
    "PlayStation Plus": (["playstation", "sony interactive"], "https://www.playstation.com/en-us/support/subscriptions/cancel-playstation-subscriptions/"),
    "Nintendo Online": (["nintendo"], "https://accounts.nintendo.com/shop/subscription"),
    "JioHotstar": (["jiohotstar", "hotstar", "jiostar"], "https://www.hotstar.com"),
    "ZEE5": (["zee5"], "https://www.zee5.com"),
    "SonyLIV": (["sonyliv", "sony liv"], "https://www.sonyliv.com"),
    "Swiggy One": (["swiggy one"], "https://www.swiggy.com"),
    "Zomato Gold": (["zomato gold"], "https://www.zomato.com"),
    "Times Prime": (["times prime", "timesprime"], None),
    "Cult.fit": (["cult.fit", "cultfit", "curefit"], None),
    "Tata Play": (["tata play", "tataplay", "tata sky"], None),
    "Airtel Xstream": (["xstream"], None),
    "Crunchyroll": (["crunchyroll"], "https://www.crunchyroll.com/account/membership"),
    "Twitch": (["twitch"], "https://www.twitch.tv/subscriptions"),
    "Notion": (["notion.so", "notion labs"], "https://www.notion.so/help/upgrade-or-downgrade-your-plan"),
    "GitHub": (["github"], "https://github.com/settings/billing"),
    "Headspace": (["headspace"], "https://www.headspace.com/subscriptions"),
    "Calm": (["calm.com"], "https://www.calm.com/account"),
    "Tinder": (["tinder"], "https://help.tinder.com"),
    "Bumble": (["bumble"], "https://bumble.com/help"),
    "Hinge": (["hinge"], "https://help.hinge.co"),
    "Strava": (["strava"], "https://www.strava.com/account"),
    "NordVPN": (["nordvpn", "nordsec"], "https://my.nordaccount.com"),
    "ExpressVPN": (["expressvpn"], "https://www.expressvpn.com/subscriptions"),
    "Sling TV": (["sling tv", "sling.com"], "https://www.sling.com/account"),
    "SiriusXM": (["siriusxm", "sirius xm"], "https://care.siriusxm.com"),
    "Pandora": (["pandora*", "pandora.com", "pandora media", "pandora plus", "pandora premium"], None),
    "Deezer": (["deezer"], "https://www.deezer.com/account/subscription"),
    "Tidal": (["tidal.com", "tidal music"], None),
    "Instacart+": (["instacart+", "instacart plus", "instacart express", "instacart membership"],
                   "https://www.instacart.com/store/account/instacart-plus"),
    "Kindle Unlimited": (["kindle unlimited", "kindle unltd"], "https://www.amazon.com/kindle-dbs/ku/ku-central"),
    "Skillshare": (["skillshare"], "https://www.skillshare.com/settings/payments"),
    "Coursera": (["coursera"], "https://www.coursera.org/my-purchases/subscriptions"),
    "Perplexity": (["perplexity"], None),
    "Walmart+": (["walmart+", "walmart plus", "wmt plus"], "https://www.walmart.com/plus/account"),
}

# Indian UPI/NACH narrations carry VPAs, IFSC codes and reference numbers around the merchant name.
_UPI_JUNK = re.compile(r"\S+@\S+|\b[a-z]{4}0[a-z0-9]{6}\b|\b(upi|nach|ach d|imps|neft|rtgs|mandate|autopay|si|mmt|bil|onl|vps|ips)\b", re.I)

# services that mostly do the same job; two or more of a kind is worth a second look
KINDS = {
    "video streaming": ["Netflix", "Disney+", "Hulu", "Max", "Paramount+", "Peacock",
                        "JioHotstar", "ZEE5", "SonyLIV", "Airtel Xstream", "Crunchyroll", "Sling TV"],
    "music": ["Spotify", "YouTube Premium", "SiriusXM", "Pandora", "Deezer", "Tidal"],
    "cloud storage": ["Dropbox", "Google One", "iCloud", "Microsoft 365"],
    "AI chat": ["ChatGPT", "Claude", "Perplexity"],
    "game subscriptions": ["Xbox Game Pass", "PlayStation Plus", "Nintendo Online"],
    "fitness": ["Peloton", "Planet Fitness", "Cult.fit"],
    "food delivery": ["DashPass", "Uber One", "Swiggy One", "Zomato Gold"],
    "online courses": ["Skillshare", "Coursera"],
    "VPN": ["NordVPN", "ExpressVPN"],
    "meditation": ["Headspace", "Calm"],
    "design tools": ["Adobe", "Canva"],
}
KIND_OF = {name: kind for kind, names in KINDS.items() for name in names}

_NOISE = re.compile(
    r"(\b(pos|ach|debit|card|purchase|recurring|payment|online|www|com|inc|llc|ltd|us|usa)\b"
    r"|#?\d{3,}|\*|x{3,}\d*|\b[a-z]{2}\s*$|[^a-z0-9+ ])"
)


# these also bill for other services under their own name ("MSFT*XBOX GAME PASS"),
# so they only win when nothing more specific is in the description
BILLERS = {"Microsoft 365", "Apple", "Amazon Prime"}


# short words that also sit inside other shops' names ("officemax.com", "canvas prints"),
# so they have to stand on their own
WHOLE_WORDS = {"max.com", "canva"}


def _mentions(word, low):
    if word in WHOLE_WORDS:
        return re.search(rf"(?<![a-z0-9]){re.escape(word)}(?![a-z0-9])", low) is not None
    return word in low


def normalize(desc):
    """'NETFLIX.COM 866-579-7172 CA' -> 'Netflix'; unknown names get a cleaned key."""
    low = desc.lower()
    hits = [name for name, (words, _) in KNOWN.items() if any(_mentions(w, low) for w in words)]
    if hits:
        return next((n for n in hits if n not in BILLERS), hits[0])
    key = _NOISE.sub(" ", _UPI_JUNK.sub(" ", low))
    key = " ".join(key.split()[:3])
    return key.title() or desc.strip()


def cancel_url(name):
    k = KNOWN.get(name)
    return k[1] if k else None


def kind(name):
    return KIND_OF.get(name)
