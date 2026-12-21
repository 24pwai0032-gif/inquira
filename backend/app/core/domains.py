"""Domain trust rules for the Source Evaluator (docs/04-agents.md, agent 5).

Code gives each source a hint before the LLM scores it:
- trusted: government, universities, international bodies, journals and academic indexes,
  statistics offices, major news organisations, large medical centres
- low: content farms, essay mills, Q&A and social sites, hosted blogs, coupon and SEO sites
- neutral: everything else

The LLM treats the hint as a strong signal, not the final word. Edit the lists here; nothing
else needs to change.
"""

from typing import Literal

from app.tools.urls import domain

Hint = Literal["trusted", "neutral", "low"]

# Top-level or second-level labels that mean a public or academic institution
# (example.gov, nih.gov, ox.ac.uk, hec.gov.pk, iitb.ac.in, who.int).
TRUSTED_TLDS = {"gov", "edu", "mil", "int"}
TRUSTED_SECOND_LEVEL = {"gov", "edu", "ac", "govt", "mil", "nic", "gouv", "gob"}

TRUSTED_DOMAINS = {
    # journals, publishers and academic indexes
    "nature.com",
    "science.org",
    "sciencedirect.com",
    "springer.com",
    "wiley.com",
    "tandfonline.com",
    "sagepub.com",
    "cambridge.org",
    "oup.com",
    "thelancet.com",
    "nejm.org",
    "bmj.com",
    "jamanetwork.com",
    "cell.com",
    "plos.org",
    "pnas.org",
    "ieee.org",
    "acm.org",
    "arxiv.org",
    "semanticscholar.org",
    "jstor.org",
    "ssrn.com",
    "nber.org",
    "aclanthology.org",
    "biorxiv.org",
    "medrxiv.org",
    "cochranelibrary.com",
    # international bodies, statistics and research institutes
    "un.org",
    "unesco.org",
    "unicef.org",
    "worldbank.org",
    "imf.org",
    "oecd.org",
    "adb.org",
    "wto.org",
    "ilo.org",
    "europa.eu",
    "ourworldindata.org",
    "pewresearch.org",
    "rand.org",
    "brookings.edu",
    "iea.org",
    "irena.org",
    # major news organisations
    "reuters.com",
    "apnews.com",
    "bbc.com",
    "bbc.co.uk",
    "nytimes.com",
    "theguardian.com",
    "ft.com",
    "economist.com",
    "washingtonpost.com",
    "wsj.com",
    "bloomberg.com",
    "npr.org",
    "aljazeera.com",
    "dawn.com",
    "thehindu.com",
    "scientificamerican.com",
    "newscientist.com",
    # large medical centres and public health services
    "mayoclinic.org",
    "clevelandclinic.org",
    "hopkinsmedicine.org",
    "nhs.uk",
}

LOW_DOMAINS = {
    # Q&A, social and user uploads
    "quora.com",
    "reddit.com",
    "pinterest.com",
    "answers.com",
    "facebook.com",
    "x.com",
    "twitter.com",
    "tiktok.com",
    "instagram.com",
    "linkedin.com",
    "medium.com",
    "youtube.com",
    "scribd.com",
    "slideshare.net",
    # homework help and essay mills
    "coursehero.com",
    "studocu.com",
    "chegg.com",
    "bartleby.com",
    "ukessays.com",
    "ivypanda.com",
    "studymoose.com",
    "gradesfixer.com",
    "papersowl.com",
    "edubirdie.com",
    # how-to farms and hosted blogs
    "ehow.com",
    "wikihow.com",
    "blogspot.com",
    "wordpress.com",
    "weebly.com",
    "wixsite.com",
    "hubpages.com",
    "ezinearticles.com",
    # app store listings are product pages, not evidence
    "play.google.com",
    "apps.apple.com",
}

# Words in a host name that almost always mean a low-quality site.
LOW_HOST_WORDS = ("coupon", "promocode", "discount", "casino", "essaywrit", "buyessay")


def _matches(host: str, names: set[str]) -> bool:
    return any(host == n or host.endswith("." + n) for n in names)


def domain_hint(url: str) -> Hint:
    host = domain(url)
    if not host:
        return "neutral"
    labels = host.split(".")
    if _matches(host, LOW_DOMAINS) or any(w in host for w in LOW_HOST_WORDS):
        return "low"
    if labels[-1] in TRUSTED_TLDS:
        return "trusted"
    if len(labels) >= 3 and labels[-2] in TRUSTED_SECOND_LEVEL:
        return "trusted"
    if _matches(host, TRUSTED_DOMAINS):
        return "trusted"
    return "neutral"
