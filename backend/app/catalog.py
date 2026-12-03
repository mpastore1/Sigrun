"""Reference content: official processes and links.

Everything a family is told to *do* lives here, in one place, so it can be
reviewed and kept current. Links were checked against official sources in
November 2026. Paperwork steps are for Ontario, Canada.
"""

from typing import List, Optional

from pydantic import BaseModel


class Link(BaseModel):
    label: str
    url: str


class PaperworkStep(BaseModel):
    key: str
    title: str
    who: str  # who usually does it
    summary: str
    details: List[str] = []
    links: List[Link] = []


class Platform(BaseModel):
    key: str
    name: str
    covers: str  # what services this account includes
    options: List[str]  # what the family can ask for
    needs: List[str]  # documents / info to have ready
    links: List[Link]
    tip: Optional[str] = None


ONTARIO_PAPERWORK: List[PaperworkStep] = [
    PaperworkStep(
        key="register_death",
        title="Register the death",
        who="Funeral home, with one family member",
        summary=(
            "The funeral director and one family member (the 'informant') fill out the Statement of Death. "
            "The funeral home submits it with the Medical Certificate of Death to the municipal clerk."
        ),
        details=[
            "Have ready: full legal name, date and place of birth, parents' names and birthplaces, marital status and spouse's name, last address, occupation.",
            "A death must be registered before a burial permit or a death certificate can be issued.",
            "Registration with the province can take up to 12 weeks.",
        ],
        links=[Link(label="Ontario: what to do when someone dies", url="https://www.ontario.ca/page/what-do-when-someone-dies")],
    ),
    PaperworkStep(
        key="proof_of_death",
        title="Get copies of the funeral home's proof of death",
        who="Ask the funeral home",
        summary=(
            "The funeral director can give you copies of a proof of death (often called the Funeral Director's "
            "Statement of Death). Many banks, phone companies and online accounts accept it while you wait for the certificate."
        ),
        details=["Ask for several copies; you'll be sending them to a lot of places."],
    ),
    PaperworkStep(
        key="death_certificate",
        title="Order the official death certificate",
        who="Any family member, from ServiceOntario",
        summary=(
            "Some organizations, like those handling the estate, insurance and government benefits, need the "
            "official certificate from the Province. You can order it once the death is registered."
        ),
        details=[
            "Online, by mail, or in person at ServiceOntario.",
            "You'll need their full name, sex, date of birth, date of death, the city or town of death, parents' names, and spouse's name if applicable.",
            "Order more than one copy.",
            "The online version doesn't include cause of death. If you need it, apply by mail or in person.",
        ],
        links=[Link(label="ServiceOntario: get a death certificate", url="https://www.ontario.ca/page/get-or-replace-an-ontario-death-certificate")],
    ),
    PaperworkStep(
        key="find_will",
        title="Find the will",
        who="The family or executor",
        summary=(
            "Look through their papers, safe or safety deposit box, and ask the lawyer who may have drafted it. "
            "The will names the executor (in Ontario, the 'estate trustee')."
        ),
    ),
    PaperworkStep(
        key="find_lawyer",
        title="Talk to an estate lawyer",
        who="The executor or family",
        summary=(
            "A lawyer can tell you whether you need probate (a Certificate of Appointment of Estate Trustee) and "
            "what the executor has to do. The Law Society's referral service connects you with a lawyer for a free "
            "consultation of up to 30 minutes."
        ),
        details=[
            "Law Society Referral Service: 1-855-947-5255, or 416-947-5255 in the GTA.",
            "Use the intake summary below so the first call is quick and focused.",
        ],
        links=[Link(label="Law Society Referral Service", url="https://lso.ca/public-resources/finding-a-lawyer-or-paralegal/law-society-referral-service")],
    ),
]


PLATFORMS: List[Platform] = [
    Platform(
        key="facebook",
        name="Facebook",
        covers="Profile, photos, Messenger",
        options=["Memorialize (adds 'Remembering' to their profile)", "Remove the account"],
        needs=["Link to their profile", "Proof of death, such as an obituary link or the death certificate"],
        links=[Link(label="Special request for a deceased person's account", url="https://www.facebook.com/help/contact/228813257197480")],
        tip="If they named a Legacy Contact, that person can manage the memorialized profile.",
    ),
    Platform(
        key="instagram",
        name="Instagram",
        covers="Profile and photos",
        options=["Memorialize", "Remove the account"],
        needs=["Their username", "Proof of death, such as an obituary link"],
        links=[Link(label="Report a deceased person's account", url="https://help.instagram.com/264154560391256")],
    ),
    Platform(
        key="google",
        name="Google",
        covers="Gmail, Google Photos, Drive, YouTube",
        options=["Close the account", "Request some of their data (reviewed case by case)"],
        needs=["Their Gmail address", "Your ID", "The death certificate"],
        links=[Link(label="Request regarding a deceased user's account", url="https://support.google.com/accounts/troubleshooter/6357590")],
        tip="Once Google closes an account, it can't hand over the contents later. Decide about photos first.",
    ),
    Platform(
        key="apple",
        name="Apple",
        covers="iCloud, photos, iPhone/iPad/Mac",
        options=["Access as their Legacy Contact (needs the access key)", "Delete the account", "Access with a court order"],
        needs=["The death certificate", "The Legacy Contact access key, if they set one up"],
        links=[
            Link(label="Request access to a deceased family member's account", url="https://support.apple.com/102431"),
            Link(label="Apple Digital Legacy", url="https://digital-legacy.apple.com"),
        ],
        tip="If you're approved as a Legacy Contact, Apple also removes Activation Lock from their devices.",
    ),
    Platform(
        key="microsoft",
        name="Microsoft",
        covers="Outlook, Hotmail, OneDrive, Xbox, Microsoft 365",
        options=["Close it yourself if you know the sign-in", "Otherwise it closes after 2 years of inactivity"],
        needs=["Their sign-in, if you have it"],
        links=[Link(label="Microsoft services when someone has died", url="https://support.microsoft.com/account-billing/ebbd2860-917e-4b39-9913-212362da6b2f")],
        tip="To stop Microsoft 365 or Xbox charges without the sign-in, cancel the card through their bank.",
    ),
    Platform(
        key="linkedin",
        name="LinkedIn",
        covers="Professional profile",
        options=["Memorialize (anyone can ask)", "Close the account (estate representative only)"],
        needs=["Link to their profile", "Your relationship to them", "Court document naming the estate representative, to close"],
        links=[Link(label="Deceased member request", url="https://www.linkedin.com/help/linkedin/ask/ts-rdmlp")],
    ),
    Platform(
        key="x",
        name="X (Twitter)",
        covers="Profile and posts",
        options=["Deactivate the account (X has no memorial option)"],
        needs=["Their @handle", "The death certificate", "Your ID"],
        links=[Link(label="Deactivate a deceased user's account", url="https://help.x.com/en/forms/account-access/deactivate-or-close-account/deactivate-account-for-deceased")],
        tip="Deactivating doesn't cancel X Premium. Cancel it where it was bought, or through the card.",
    ),
]

PLATFORM_BY_KEY = {p.key: p for p in PLATFORMS}
PAPERWORK_KEYS = {s.key for s in ONTARIO_PAPERWORK}

FIND_MORE_TIPS = [
    "Look at their last few months of bank and credit card statements for recurring charges (streaming, apps, memberships).",
    "If you can read their email, search for words like 'welcome', 'receipt', 'subscription', 'verify your email' and 'password reset'.",
    "Check their phone's home screen and their saved passwords list, if the family has access.",
    "Search their name online to find profiles you didn't know about.",
]

GOOD_PRACTICE = [
    "Use each company's official request, not their password. Logging in as them usually breaks the site's rules and can cause legal trouble.",
    "Save photos and anything precious before asking for an account to be closed.",
    "Cancel paid subscriptions through the card or bank if you can't sign in.",
    "Ask Equifax and TransUnion to flag their credit file as deceased. It helps prevent identity theft.",
]
