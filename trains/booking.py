"""
Where users go to buy a ticket.

This site does NOT sell tickets and does NOT take payments. It only links to
the official platforms. The links are fixed here, and never taken from the
visitor's request, so nobody can use the site to send people elsewhere.

Check these links now and then. App-store addresses can change.
"""

OFFICIAL_LINKS = {
    "irctc_web": {
        "name": "IRCTC website",
        "url": "https://www.irctc.co.in/",
    },
    "railone_android": {
        "name": "RailOne on Google Play",
        "url": "https://play.google.com/store/apps/details?id=org.cris.aikyam",
    },
    "railone_ios": {
        "name": "RailOne on the App Store",
        "url": "https://apps.apple.com/in/app/railone/id6473384334",
    },
}

ALLOWED_HOSTS = {"www.irctc.co.in", "play.google.com", "apps.apple.com"}
