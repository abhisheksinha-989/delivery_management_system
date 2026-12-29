"""FastShip frontend.  Run:  streamlit run streamlit_app.py"""
import os
from datetime import date, datetime, time, timedelta, timezone
from uuid import UUID

import httpx
import streamlit as st

API_URL = os.getenv("API_URL", "http://localhost:8000").rstrip("/")
PUBLIC_API_URL = os.getenv("PUBLIC_API_URL", API_URL).rstrip("/")
IST = timezone(timedelta(hours=5, minutes=30))
ROLES = {"Seller": "seller", "Delivery partner": "partner"}
TAGS = ["express", "standard", "fragile", "heavy", "international", "domestic",
        "temperature_controlled", "gift", "return", "documents"]
# statuses a partner may set from each current status (mirrors the backend)
NEXT = {
    "placed": ["in_transit"],
    "in_transit": ["in_transit", "out_for_delivery"],
    "out_for_delivery": ["out_for_delivery", "in_transit", "delivered"],
}

st.set_page_config(page_title="FastShip", page_icon="📦")
state = st.session_state
state.setdefault("token", None)
state.setdefault("recent", [])


def label(value: str) -> str:
    return value.replace("_", " ").capitalize()


def when(value: str | None) -> str:
    if not value:
        return "To be confirmed"
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    return parsed.astimezone(IST).strftime("%d %b %Y, %H:%M")


def logout_locally():
    for key in list(state.keys()):
        del state[key]


def api(method: str, path: str, **kwargs):
    """Call the backend. Returns the JSON body, or None after showing the error."""
    headers = {"Authorization": f"Bearer {state.token}"} if state.get("token") else {}
    try:
        response = httpx.request(method, API_URL + path, headers=headers, timeout=30, **kwargs)
    except httpx.HTTPError:
        st.error(f"Can't reach the API at {API_URL}. Check that uvicorn is running.")
        return None
    try:
        body = response.json()
    except ValueError:
        body = {}
    if not response.is_error:
        return body

    detail = body.get("detail") if isinstance(body, dict) else None
    if isinstance(detail, list):  # FastAPI validation errors
        detail = "; ".join(f"{e['loc'][-1]}: {e['msg']}" for e in detail)
    if response.status_code == 401 and state.get("token"):
        logout_locally()
        state.flash = "Your session ended. Please log in again."
        st.rerun()
    st.error(detail or f"Request failed ({response.status_code}).")
    return None


def done(message: str):
    state.flash = message
    st.rerun()


def remember(shipment_id: str):
    state.recent = [shipment_id] + [i for i in state.recent if i != shipment_id][:9]


def open_shipment(shipment_id: str):
    state.open_id = shipment_id
    state.page = "Shipment"


def parse_zips(text: str) -> list[int] | None:
    try:
        return [int(z) for z in text.replace(" ", "").split(",") if z]
    except ValueError:
        st.error("Zip codes must be numbers separated by commas.")
        return None


def auth_page():
    st.title("📦 FastShip")
    role_name = st.radio("I am a", list(ROLES), horizontal=True)
    role = ROLES[role_name]
    log_in, sign_up, help_tab = st.tabs(["Log in", "Sign up", "Trouble logging in"])

    with log_in, st.form("login"):
        email = st.text_input("Email")
        password = st.text_input("Password", type="password")
        if st.form_submit_button("Log in", type="primary"):
            if not email or not password:
                st.error("Enter your email and password.")
            else:
                body = api("POST", f"/{role}/token",
                           data={"username": email.strip(), "password": password})
                if body:
                    state.token = body["access_token"]
                    state.role = role
                    state.email = email.strip()
                    st.rerun()

    with sign_up, st.form(f"signup_{role}"):
        data = {
            "name": st.text_input("Name"),
            "email": st.text_input("Email").strip(),
            "password": st.text_input("Password (8 to 72 characters)", type="password"),
        }
        if role == "seller":
            data["address"] = st.text_input("Address") or None
            data["zip_code"] = st.number_input("Zip code", min_value=1, value=None, step=1)
        else:
            zips = st.text_input("Zip codes you serve", placeholder="11001, 11002")
            data["max_handling_capacity"] = st.number_input("Maximum active shipments", 0, value=10)
        if st.form_submit_button("Create account", type="primary"):
            if role == "partner":
                data["serviceable_zip_codes"] = parse_zips(zips)
            missing = not data["name"] or not data["email"] or not data["password"]
            if role == "seller":
                missing = missing or data["zip_code"] is None
            else:
                missing = missing or not data["serviceable_zip_codes"]
            if missing:
                st.error("Fill in every field (address is optional).")
            elif api("POST", f"/{role}/signup", json=data) is not None:
                st.success("Account created. Open the link in your email, then log in.")

    with help_tab:
        email = st.text_input("Account email", key="help_email").strip()
        left, right = st.columns(2)
        if left.button("Resend verification email", disabled=not email):
            body = api("POST", f"/{role}/resend_verification", params={"email": email})
            if body:
                st.success(body["detail"])
        if right.button("Send password reset link", disabled=not email):
            if api("GET", f"/{role}/forgot_password", params={"email": email}) is not None:
                st.success("If the account exists, a reset link was emailed.")


def seller_actions(shipment: dict, status: str | None):
    sid = shipment["id"]
    names = [t["name"] for t in shipment["tags"]]
    st.subheader("Tags")
    add, remove = st.columns(2)
    new_tag = add.selectbox("Tag to add", [t for t in TAGS if t not in names],
                            format_func=label, key=f"add_{sid}")
    if add.button("Add tag", disabled=new_tag is None):
        if api("POST", "/shipment/tag", params={"id": sid, "tag": new_tag}):
            done("Tag added.")
    old_tag = remove.selectbox("Tag to remove", names, format_func=label, key=f"rm_{sid}")
    if remove.button("Remove tag", disabled=old_tag is None):
        if api("DELETE", "/shipment/tag", params={"id": sid, "tag": old_tag}):
            done("Tag removed.")

    st.subheader("Cancel or delete")
    sure = st.checkbox("I'm sure", key=f"sure_{sid}")
    left, right = st.columns(2)
    if left.button("Cancel shipment", disabled=not sure or status not in NEXT):
        if api("POST", "/shipment/cancel", params={"id": sid}):
            done("Shipment cancelled.")
    if right.button("Delete shipment", disabled=not sure):
        if api("DELETE", "/shipment/", params={"id": sid}) is not None:
            state.recent = [i for i in state.recent if i != sid]
            state.open_id = ""
            done("Shipment deleted.")


def partner_actions(shipment: dict, status: str | None):
    sid = shipment["id"]
    st.subheader("Update shipment")
    if status not in NEXT:
        st.info("This shipment is closed and can't be updated.")
        return
    new_status = st.selectbox("New status", [None] + NEXT[status], key=f"status_{sid}_{status}",
                              format_func=lambda s: label(s) if s else "No status change")
    with st.form(f"update_{sid}", clear_on_submit=True):
        location = st.number_input("Current zip code (optional)", min_value=1, value=None, step=1)
        description = st.text_input("Note (optional)")
        code = st.text_input("Customer's delivery code") if new_status == "delivered" else ""
        change_eta = st.checkbox("Change estimated delivery")
        left, right = st.columns(2)
        eta_day = left.date_input("Date (IST)", value=date.today() + timedelta(days=1))
        eta_time = right.time_input("Time (IST)", value=time(18, 0))
        if not st.form_submit_button("Save update", type="primary"):
            return

    update = {"status": new_status, "location": location, "description": description or None}
    if change_eta:
        update["estimated_delivery"] = datetime.combine(eta_day, eta_time, IST).isoformat()
    if new_status == "delivered":
        if not code.strip().isdecimal():
            st.error("Enter the numeric delivery code.")
            return
        update["verification_code"] = int(code)
    update = {k: v for k, v in update.items() if v is not None}
    if not update:
        st.error("Change at least one thing before saving.")
    elif api("PATCH", "/shipment/", params={"id": sid}, json=update):
        done("Shipment updated.")


def shipment_page():
    typed = st.text_input("Shipment ID", value=state.get("open_id", "")).strip()
    state.open_id = typed
    if state.recent:
        st.caption("Recently opened")
        for sid in state.recent[:5]:
            st.button(sid, key=f"recent_{sid}", on_click=open_shipment, args=(sid,))
    if not typed:
        st.info("Paste a shipment ID, or pick one from the Tagged page.")
        return
    try:
        sid = str(UUID(typed))
    except ValueError:
        st.error("That isn't a valid shipment ID.")
        return
    shipment = api("GET", "/shipment/", params={"id": sid})
    if not shipment:
        return
    remember(sid)

    timeline = shipment["timeline"]
    status = timeline[-1]["status"] if timeline else None
    st.header(shipment["content"])
    a, b, c = st.columns(3)
    a.metric("Status", label(status) if status else "Unknown")
    b.metric("Weight", f"{shipment['weight']} kg")
    c.metric("Destination", str(shipment["destination"]))
    st.write(f"Estimated delivery: {when(shipment['estimated_delivery'])}")
    if shipment["tags"]:
        st.write("Tags: " + ", ".join(label(t["name"]) for t in shipment["tags"]))
    st.link_button("Open public tracking page", f"{PUBLIC_API_URL}/shipment/track?id={sid}")

    st.subheader("History")
    for event in reversed(timeline):
        st.markdown(f"**{label(event['status'])}**, {when(event['created_at'])}")
        st.text(f"{event['description'] or ''} (zip {event['location']})")

    actions = seller_actions if state.role == "seller" else partner_actions
    actions(shipment, status)


def new_shipment_page():
    st.header("New shipment")
    with st.form("new_shipment"):
        content = st.text_input("What's inside?")
        weight = st.number_input("Weight (kg)", 0.1, 25.0, 1.0, step=0.1)
        destination = st.number_input("Destination zip code", min_value=1, value=None, step=1)
        email = st.text_input("Customer email").strip()
        phone = st.text_input("Customer phone (optional)", max_chars=15).strip()
        if st.form_submit_button("Create shipment", type="primary"):
            if not content or not email or destination is None:
                st.error("Enter the contents, destination and customer email.")
                return
            body = api("POST", "/shipment/", json={
                "content": content, "weight": weight, "destination": destination,
                "client_contact_email": email, "client_contact_phone": phone or None})
            if body:
                remember(body["id"])
                state.goto = body["id"]
                done("Shipment created.")


def tagged_page():
    st.header("Shipments by tag")
    tag = st.selectbox("Tag", TAGS, format_func=label)
    shipments = api("GET", "/shipment/tagged", params={"tag_name": tag})
    if shipments == []:
        st.info("No shipments have this tag yet.")
    for s in shipments or []:
        status = s["timeline"][-1]["status"] if s["timeline"] else "unknown"
        with st.container(border=True):
            st.text(f"{s['content']} to {s['destination']}: {label(status)}")
            st.button("Open", key=f"open_{s['id']}", on_click=open_shipment, args=(s["id"],))


def profile_page():
    st.header("Service area and capacity")
    st.caption("Leave a field empty to keep its current value.")
    with st.form("profile", clear_on_submit=True):
        zips = st.text_input("Zip codes you serve", placeholder="11001, 11002")
        capacity = st.number_input("Maximum active shipments", min_value=0, value=None, step=1)
        if st.form_submit_button("Save changes", type="primary"):
            update = {}
            if zips.strip():
                parsed = parse_zips(zips)
                if parsed is None:
                    return
                update["serviceable_zip_codes"] = parsed
            if capacity is not None:
                update["max_handling_capacity"] = capacity
            if not update:
                st.error("Fill in at least one field.")
            elif api("POST", "/partner/", json=update):
                st.success("Changes saved.")


if "flash" in state:
    st.success(state.pop("flash"))

if not state.token:
    auth_page()
else:
    if "goto" in state:  # must run before the menu widget is drawn
        open_shipment(state.pop("goto"))
    pages = {"Shipment": shipment_page, "Tagged": tagged_page}
    if state.role == "seller":
        pages["New shipment"] = new_shipment_page
    else:
        pages["Profile"] = profile_page
    with st.sidebar:
        st.title("📦 FastShip")
        st.text(state.email)
        page = st.radio("Menu", list(pages), key="page")
        if st.button("Log out"):
            if api("POST", f"/{state.role}/logout") is not None:
                logout_locally()
                st.rerun()
    pages[page]()