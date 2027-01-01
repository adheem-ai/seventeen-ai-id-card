import io
import re
import uuid
from datetime import datetime
from urllib.parse import quote

import qrcode
import streamlit as st
from PIL import Image, ImageDraw, ImageFont
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas
from supabase import create_client


st.set_page_config(
    page_title="SEVENTEEN AI | Membership System",
    page_icon="🪪",
    layout="wide"
)

st.markdown("""
<style>
.stApp { background-color: #f5f7fb; }
div[data-testid="stMetric"] {
    background: white; padding: 16px; border-radius: 12px;
    border: 1px solid #e5e7eb;
}
</style>
""", unsafe_allow_html=True)


@st.cache_resource
def get_supabase():
    return create_client(
        st.secrets["SUPABASE_URL"],
        st.secrets["SUPABASE_KEY"]
    )


supabase = get_supabase()

DEFAULTS = {
    "logged_in": False,
    "access_token": None,
    "refresh_token": None,
    "admin_profile": None,
    "supabase_session_ready": False
}

for key, value in DEFAULTS.items():
    if key not in st.session_state:
        st.session_state[key] = value


def get_font(size, bold=False):
    path = (
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
        if bold else
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
    )
    try:
        return ImageFont.truetype(path, size)
    except Exception:
        return ImageFont.load_default()


def log_activity(action, member_id=None, member_name=None, details=""):
    profile = st.session_state.get("admin_profile") or {}
    try:
        supabase.table("activity_logs").insert({
            "action": action,
            "member_id": member_id,
            "member_name": member_name,
            "details": details,
            "performed_by": profile.get("full_name", "Admin")
        }).execute()
    except Exception as exc:
        st.warning(f"Activity log could not be saved: {exc}")


def get_member(member_id):
    result = (
        supabase.table("members")
        .select("*")
        .eq("member_id", member_id)
        .limit(1)
        .execute()
    )
    return result.data[0] if result.data else None


def generate_member_id():
    year = datetime.now().year
    prefix = f"SAI-{year}-"
    result = (
        supabase.table("members")
        .select("member_id")
        .like("member_id", f"{prefix}%")
        .execute()
    )
    numbers = []
    for item in result.data:
        try:
            numbers.append(int(item["member_id"].split("-")[-1]))
        except (ValueError, IndexError, AttributeError):
            continue
    return f"{prefix}{max(numbers, default=0) + 1:03d}"


def upload_photo(uploaded_file, member_id):
    if uploaded_file is None:
        return None
    extension = uploaded_file.name.rsplit(".", 1)[-1].lower()
    if extension not in ("jpg", "jpeg", "png"):
        raise ValueError("Only JPG and PNG photos are supported.")
    file_path = f"{member_id}/{uuid.uuid4()}.{extension}"
    supabase.storage.from_("members_photos").upload(
        file_path,
        uploaded_file.getvalue(),
        {
            "content-type": uploaded_file.type,
            "upsert": "true"
        }
    )
    return supabase.storage.from_("members_photos").get_public_url(file_path)


def make_qr(member_id):
    app_url = st.secrets.get("APP_URL", "").rstrip("/")
    if not app_url:
        raise ValueError("APP_URL is missing from Streamlit Secrets.")
    verification_url = f"{app_url}/?verify={quote(member_id)}"
    qr = qrcode.QRCode(
        version=4,
        error_correction=qrcode.constants.ERROR_CORRECT_H,
        box_size=8,
        border=3
    )
    qr.add_data(verification_url)
    qr.make(fit=True)
    return qr.make_image(
        fill_color="#10264d",
        back_color="white"
    ).convert("RGB")


def make_membership_card(member):
    width, height = 1000, 1500
    card = Image.new("RGB", (width, height), "#ffffff")
    draw = ImageDraw.Draw(card)
    navy, gold, grey = "#10264d", "#d4a83f", "#64748b"

    draw.rectangle((0, 0, width, 330), fill=navy)
    try:
        logo = Image.open("logo.jpg").convert("RGBA")
        logo.thumbnail((180, 180))
        card.paste(logo, (410, 35), logo)
    except Exception:
        pass

    draw.text((width // 2, 245), "SEVENTEEN AI", fill="white",
              font=get_font(52, True), anchor="mm")
    draw.text((width // 2, 300), "DIGITAL MEMBERSHIP CARD", fill=gold,
              font=get_font(24, True), anchor="mm")

    if member.get("photo_path"):
        try:
            import requests
            response = requests.get(member["photo_path"], timeout=15)
            response.raise_for_status()
            photo = Image.open(io.BytesIO(response.content)).convert("RGB")
            photo.thumbnail((320, 320))
            card.paste(photo, ((width - photo.width) // 2, 375))
        except Exception:
            pass

    draw.text((width // 2, 755), member.get("full_name", ""), fill=navy,
              font=get_font(43, True), anchor="mm")

    details = [
        ("ROLE", member.get("role", "")),
        ("DEPARTMENT", member.get("department") or "Not assigned"),
        ("MEMBER ID", member.get("member_id", "")),
        ("STATUS", member.get("status", "Active"))
    ]
    y = 850
    for label, value in details:
        draw.text((120, y), label, fill=grey, font=get_font(22, True))
        draw.text((120, y + 42), str(value), fill=navy,
                  font=get_font(30, True))
        y += 135

    qr = make_qr(member["member_id"])
    qr.thumbnail((210, 210))
    card.paste(qr, (395, 1250))
    draw.text((width // 2, 1470), "TOGETHER WE GROW", fill=gold,
              font=get_font(25, True), anchor="mm")

    output = io.BytesIO()
    card.save(output, format="PNG")
    output.seek(0)
    return output


def make_pdf(card_image):
    output = io.BytesIO()
    pdf = canvas.Canvas(output, pagesize=A4)
    page_width, page_height = A4
    image = Image.open(io.BytesIO(card_image.getvalue()))
    image_buffer = io.BytesIO()
    image.save(image_buffer, format="PNG")
    image_buffer.seek(0)

    card_width = 250
    card_height = card_width * image.height / image.width
    pdf.drawImage(
        image_buffer,
        (page_width - card_width) / 2,
        (page_height - card_height) / 2,
        width=card_width,
        height=card_height
    )
    pdf.save()
    output.seek(0)
    return output


def can_manage_members(role):
    return role in ("CEO", "HR_ADMIN")


def login_page():
    st.title("SEVENTEEN AI")
    st.subheader("Digital Membership Administration")
    st.write("Sign in using your individual administrator account.")

    with st.form("login_form"):
        email = st.text_input("Email")
        password = st.text_input("Password", type="password")
        submit = st.form_submit_button("Sign In", use_container_width=True)

    if submit:
        try:
            response = supabase.auth.sign_in_with_password({
                "email": email.strip(),
                "password": password
            })
            session = response.session
            user = response.user
            if not session or not user:
                st.error("Login failed. Check your details.")
                return

            profile_response = (
                supabase.table("admin_profiles")
                .select("*")
                .eq("id", user.id)
                .eq("is_active", True)
                .limit(1)
                .execute()
            )
            if not profile_response.data:
                supabase.auth.sign_out()
                st.error("Your account has no active administrator profile.")
                return

            st.session_state.access_token = session.access_token
            st.session_state.refresh_token = session.refresh_token
            st.session_state.admin_profile = profile_response.data[0]
            st.session_state.logged_in = True
            st.session_state.supabase_session_ready = True
            st.rerun()
        except Exception:
            st.error("Unable to sign in. Check your email and password.")


# Public QR verification is available without an administrator login.
verify_id = st.query_params.get("verify")
if verify_id:
    st.title("SEVENTEEN AI")
    st.subheader("Membership Verification")
    try:
        response = supabase.rpc(
            "verify_member",
            {"p_member_id": verify_id}
        ).execute()
        member = response.data
        if isinstance(member, list):
            member = member[0] if member else None

        if not member or member.get("error"):
            st.error("This membership ID could not be verified.")
        else:
            st.success("Membership record found.")
            st.write("**Name:**", member.get("full_name"))
            st.write("**Member ID:**", member.get("member_id"))
            st.write("**Role:**", member.get("role"))
            st.write("**Department:**", member.get("department") or "Not assigned")
            if member.get("status") == "Active":
                st.success("Membership Status: ACTIVE")
            else:
                st.warning(f"Membership Status: {member.get('status')}")
    except Exception:
        st.error("Verification is temporarily unavailable. Please try again.")
    st.caption("SEVENTEEN AI | TOGETHER WE GROW")
    st.stop()


if not st.session_state.logged_in:
    login_page()
    st.stop()


# Restore the authenticated Supabase session on Streamlit reruns.
try:
    if not st.session_state.supabase_session_ready:
        supabase.auth.set_session(
            st.session_state.access_token,
            st.session_state.refresh_token
        )
        st.session_state.supabase_session_ready = True
except Exception:
    st.session_state.logged_in = False
    st.session_state.supabase_session_ready = False
    st.session_state.admin_profile = None
    st.error("Your session has expired. Please sign in again.")
    st.rerun()


profile = st.session_state.get("admin_profile") or {}
admin_role = profile.get("role")
admin_name = profile.get("full_name")
admin_department = profile.get("department")

if admin_role not in ("CEO", "HR_ADMIN", "DEPARTMENT_HEAD"):
    st.error("Your administrator role is not recognized.")
    st.stop()


st.sidebar.title("SEVENTEEN AI")
st.sidebar.caption("Digital Membership System")
st.sidebar.write(f"**{admin_name}**")
st.sidebar.write(f"Role: {admin_role}")
if admin_department:
    st.sidebar.write(f"Department: {admin_department}")

if st.sidebar.button("Sign Out", use_container_width=True):
    try:
        supabase.auth.sign_out()
    except Exception:
        pass
    for key, value in DEFAULTS.items():
        st.session_state[key] = value
    st.rerun()


try:
    members_response = (
        supabase.table("members")
        .select("*")
        .order("created_at", desc=True)
        .execute()
    )
    members = members_response.data or []
except Exception as exc:
    st.error(f"Could not load members: {exc}")
    st.stop()


st.title("Membership Dashboard")
st.caption("SEVENTEEN AI | TOGETHER WE GROW")

total_members = len(members)
active_members = sum(1 for m in members if m.get("status") == "Active")
inactive_members = total_members - active_members
departments = {m.get("department") for m in members if m.get("department")}
roles = {m.get("role") for m in members if m.get("role")}

col1, col2, col3, col4, col5 = st.columns(5)
col1.metric("Total Members", total_members)
col2.metric("Active", active_members)
col3.metric("Inactive", inactive_members)
col4.metric("Departments", len(departments))
col5.metric("Roles", len(roles))


tab_names = ["Members", "Register Member", "Membership Card", "Activity Logs"]
if admin_role == "CEO":
    tab_names.append("Admin Profiles")
tabs = st.tabs(tab_names)


# MEMBER DIRECTORY
with tabs[0]:
    st.subheader("Member Directory")
    search = st.text_input("Search by name or membership ID", key="member_search")
    filtered_members = members
    if search:
        filtered_members = [
            m for m in members
            if search.lower() in m.get("full_name", "").lower()
            or search.lower() in m.get("member_id", "").lower()
        ]

    for member in filtered_members:
        member_id = member["member_id"]
        with st.expander(f"{member.get('full_name')} — {member_id}"):
            st.write("**Role:**", member.get("role"))
            st.write("**Department:**", member.get("department"))
            st.write("**Status:**", member.get("status"))
            st.write("**Email:**", member.get("email"))
            if member.get("photo_path"):
                st.image(member["photo_path"], width=120)

            if can_manage_members(admin_role):
                with st.form(f"edit_{member_id}"):
                    name = st.text_input("Full name", value=member.get("full_name", ""))
                    email = st.text_input("Email", value=member.get("email", ""))
                    role = st.text_input("Role", value=member.get("role", ""))
                    department = st.text_input(
                        "Department", value=member.get("department") or ""
                    )
                    status = st.selectbox(
                        "Membership status",
                        ["Active", "Inactive"],
                        index=0 if member.get("status") == "Active" else 1
                    )
                    save = st.form_submit_button("Save Changes")

                if save:
                    try:
                        supabase.table("members").update({
                            "full_name": name.strip(),
                            "email": email.strip(),
                            "role": role.strip(),
                            "department": department.strip() or None,
                            "status": status
                        }).eq("member_id", member_id).execute()
                        log_activity(
                            "Member Updated", member_id, name,
                            "Member information updated."
                        )
                        st.success("Member updated.")
                        st.rerun()
                    except Exception as exc:
                        st.error(f"Update failed: {exc}")

                if st.button("Delete Member", key=f"delete_{member_id}"):
                    st.session_state[f"confirm_delete_{member_id}"] = True

                if st.session_state.get(f"confirm_delete_{member_id}", False):
                    st.warning("Are you sure you want to delete this member?")
                    yes, no = st.columns(2)
                    if yes.button("Confirm Delete", key=f"yes_{member_id}"):
                        try:
                            supabase.table("members").delete().eq(
                                "member_id", member_id
                            ).execute()
                            log_activity(
                                "Member Deleted", member_id,
                                member["full_name"], "Member record deleted."
                            )
                            st.session_state[f"confirm_delete_{member_id}"] = False
                            st.success("Member deleted.")
                            st.rerun()
                        except Exception as exc:
                            st.error(f"Deletion failed: {exc}")
                    if no.button("Cancel", key=f"no_{member_id}"):
                        st.session_state[f"confirm_delete_{member_id}"] = False
                        st.rerun()


# REGISTER MEMBER
with tabs[1]:
    st.subheader("Register a New Member")
    if not can_manage_members(admin_role):
        st.info("Only the CEO and HR Admin can register members.")
    else:
        with st.form("registration_form"):
            full_name = st.text_input("Full Name")
            email = st.text_input("Email Address")
            role = st.text_input("Role")
            department = st.text_input("Department")
            photo = st.file_uploader("Upload Member Photo", type=["jpg", "jpeg", "png"])
            submit_member = st.form_submit_button(
                "Register Member", use_container_width=True
            )

        if submit_member:
            if not all([full_name.strip(), email.strip(), role.strip()]):
                st.error("Please complete the name, email and role fields.")
            elif not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", email.strip()):
                st.error("Enter a valid email address.")
            else:
                try:
                    member_id = generate_member_id()
                    photo_url = upload_photo(photo, member_id) if photo else None
                    new_member = {
                        "member_id": member_id,
                        "full_name": full_name.strip(),
                        "email": email.strip(),
                        "role": role.strip(),
                        "department": department.strip() or None,
                        "photo_path": photo_url,
                        "status": "Active"
                    }
                    supabase.table("members").insert(new_member).execute()
                    log_activity(
                        "Member Registered", member_id, full_name,
                        "New member registered."
                    )
                    st.success(f"Member registered successfully. ID: {member_id}")
                    st.rerun()
                except Exception as exc:
                    st.error(f"Registration failed: {exc}")


# MEMBERSHIP CARD
with tabs[2]:
    st.subheader("Generate Membership Card")
    member_ids = [m["member_id"] for m in members]
    selected_id = st.selectbox(
        "Select Membership ID",
        member_ids if member_ids else ["No members registered"]
    )
    if member_ids:
        selected_member = get_member(selected_id)
        if selected_member:
            st.write(f"**Member:** {selected_member['full_name']}")
            try:
                card = make_membership_card(selected_member)
                st.image(card, width=320)
                st.download_button(
                    "Download Membership Card (PNG)",
                    data=card.getvalue(),
                    file_name=f"{selected_id}.png",
                    mime="image/png"
                )
                pdf = make_pdf(card)
                st.download_button(
                    "Download Membership Card (PDF)",
                    data=pdf.getvalue(),
                    file_name=f"{selected_id}.pdf",
                    mime="application/pdf"
                )
            except Exception as exc:
                st.error(f"Card generation failed: {exc}")


# ACTIVITY LOGS
with tabs[3]:
    st.subheader("System Activity Logs")
    if admin_role not in ("CEO", "HR_ADMIN"):
        st.info("Only the CEO and HR Admin can view activity logs.")
    else:
        try:
            logs_response = (
                supabase.table("activity_logs")
                .select("*")
                .order("created_at", desc=True)
                .limit(200)
                .execute()
            )
            logs = logs_response.data or []
            actions = sorted({
                log.get("action", "") for log in logs if log.get("action")
            })
            selected_action = st.selectbox("Filter by action", ["All"] + actions)
            if selected_action != "All":
                logs = [log for log in logs if log.get("action") == selected_action]

            for log in logs:
                with st.container(border=True):
                    st.write(f"**{log.get('action')}**")
                    st.caption(
                        f"{log.get('created_at')} | By: {log.get('performed_by')}"
                    )
                    if log.get("member_name"):
                        st.write(f"Member: {log.get('member_name')}")
                    if log.get("member_id"):
                        st.write(f"ID: {log.get('member_id')}")
                    if log.get("details"):
                        st.write(log.get("details"))
        except Exception as exc:
            st.error(f"Could not load activity logs: {exc}")


# ADMIN PROFILES - CEO ONLY
if admin_role == "CEO":
    with tabs[4]:
        st.subheader("Administrator Profiles")
        st.info(
            "Create administrator login accounts in Supabase Authentication. "
            "Then add their profile here."
        )
        try:
            profiles_response = (
                supabase.table("admin_profiles")
                .select("*")
                .order("created_at", desc=True)
                .execute()
            )
            admin_profiles = profiles_response.data or []
            for admin in admin_profiles:
                with st.expander(f"{admin.get('full_name')} — {admin.get('role')}"):
                    st.write("**User ID:**", admin.get("id"))
                    st.write("**Department:**", admin.get("department"))
                    st.write("**Active:**", admin.get("is_active"))
                    if admin.get("id") != profile.get("id"):
                        new_status = st.checkbox(
                            "Administrator Active",
                            value=admin.get("is_active", True),
                            key=f"admin_active_{admin['id']}"
                        )
                        if st.button(
                            "Update Administrator Status",
                            key=f"update_admin_{admin['id']}"
                        ):
                            supabase.table("admin_profiles").update({
                                "is_active": new_status
                            }).eq("id", admin["id"]).execute()
                            st.success("Administrator status updated.")
                            st.rerun()
        except Exception as exc:
            st.error(f"Could not load administrator profiles: {exc}")


st.divider()
st.caption("SEVENTEEN AI | TOGETHER WE GROW")
st.caption("Digital Membership Management System")
