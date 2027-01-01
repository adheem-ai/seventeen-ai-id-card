Python

import io
from datetime import datetime

import qrcode
import requests
import streamlit as st
from PIL import Image, ImageDraw, ImageFont, ImageOps
from supabase import create_client


# --------------------------------------------------
# FONT FUNCTION
# --------------------------------------------------
def get_font(size):
    try:
        return ImageFont.truetype(
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
            size
        )
    except OSError:
        return ImageFont.load_default()


# --------------------------------------------------
# PAGE SETTINGS
# --------------------------------------------------
st.set_page_config(
    page_title="SEVENTEEN AI Membership",
    page_icon="🪪",
    layout="centered"
)


# --------------------------------------------------
# CONNECT TO SUPABASE
# --------------------------------------------------
supabase = create_client(
    st.secrets["SUPABASE_URL"],
    st.secrets["SUPABASE_KEY"]
)

BUCKET = "members_photos"

st.title("SEVENTEEN AI")
st.subheader("Digital Membership System")


# --------------------------------------------------
# ACTIVITY LOGGING FUNCTION
# --------------------------------------------------
def log_activity(action, member_id, member_name, details):
    try:
        supabase.table("activity_logs").insert({
            "action": action,
            "member_id": member_id,
            "member_name": member_name,
            "details": details,
            "performed_by": "Admin"
        }).execute()

    except Exception as e:
        st.error(f"Activity logging failed: {e}")


# --------------------------------------------------
# PUBLIC QR VERIFICATION
# --------------------------------------------------
params = st.query_params
verify_id = params.get("verify")

if verify_id:
    st.header("Membership Verification")

    try:
        result = (
            supabase.table("members")
            .select("*")
            .eq("member_id", verify_id)
            .execute()
        )

        if result.data:
            member = result.data[0]

            if member.get("status", "Active") == "Active":
                st.success("✓ ACTIVE MEMBER")
            else:
                st.error("⚠ INACTIVE MEMBERSHIP")

            st.write("**Status:**", member.get("status", "Active"))
            st.write("**Name:**", member.get("full_name", ""))
            st.write("**Membership ID:**", member.get("member_id", ""))
            st.write("**Role:**", member.get("role", ""))
            st.write(
                "**Department:**",
                member.get("department") or "Not specified"
            )

            if member.get("photo_path"):
                st.image(member["photo_path"], width=180)

        else:
            st.error("Membership not found.")

    except Exception as e:
        st.error(f"Verification error: {e}")

    st.stop()


# --------------------------------------------------
# ADMIN LOGIN
# --------------------------------------------------
st.sidebar.title("Administration")

admin_password = st.secrets["ADMIN_PASSWORD"]

entered_password = st.sidebar.text_input(
    "Admin Password",
    type="password"
)

if entered_password != admin_password:
    st.info("Welcome to SEVENTEEN AI Digital Membership.")
    st.warning(
        "Administrator login is required to register and manage members."
    )
    st.stop()


# --------------------------------------------------
# ADMIN DASHBOARD
# --------------------------------------------------
st.divider()
st.header("SEVENTEEN AI Admin Dashboard")

try:
    dashboard_data = (
        supabase.table("members")
        .select("*")
        .execute()
    )

    members = dashboard_data.data or []

    total_members = len(members)

    active_members = sum(
        1 for m in members
        if m.get("status", "Active") == "Active"
    )

    inactive_members = total_members - active_members

    departments = {
        m.get("department")
        for m in members
        if m.get("department")
    }

    roles = {
        m.get("role")
        for m in members
        if m.get("role")
    }

    col1, col2, col3 = st.columns(3)
    col1.metric("Total Members", total_members)
    col2.metric("Active Members", active_members)
    col3.metric("Inactive Members", inactive_members)

    col4, col5 = st.columns(2)
    col4.metric("Departments", len(departments))
    col5.metric("Different Roles", len(roles))

    st.subheader("Registered Members")

    if members:
        st.dataframe(
            members,
            use_container_width=True
        )
    else:
        st.info("No members registered yet.")

except Exception as e:
    st.error(f"Dashboard error: {e}")


# --------------------------------------------------
# MEMBER MANAGEMENT
# --------------------------------------------------
st.divider()
st.header("Member Management")

try:
    all_members = (
        supabase.table("members")
        .select("*")
        .order("created_at", desc=True)
        .execute()
    )

    member_list = all_members.data or []

    if member_list:

        member_options = {
            f"{m['member_id']} - {m['full_name']}":
                m["member_id"]
            for m in member_list
        }

        selected_member = st.selectbox(
            "Select a member",
            list(member_options.keys())
        )

        selected_id = member_options[selected_member]

        selected_result = (
            supabase.table("members")
            .select("*")
            .eq("member_id", selected_id)
            .execute()
        )

        if selected_result.data:

            member = selected_result.data[0]

            with st.form("edit_member_form"):

                st.subheader("Edit Member Details")

                new_member_id = st.text_input(
                    "Membership ID",
                    value=member.get("member_id", "")
                )

                new_name = st.text_input(
                    "Full Name",
                    value=member.get("full_name", "")
                )

                new_email = st.text_input(
                    "Email",
                    value=member.get("email", "")
                )

                new_role = st.text_input(
                    "Role",
                    value=member.get("role", "")
                )

                new_department = st.text_input(
                    "Department",
                    value=member.get("department") or ""
                )

                current_status = member.get("status", "Active")

                new_status = st.selectbox(
                    "Membership Status",
                    ["Active", "Inactive"],
                    index=(
                        0 if current_status == "Active" else 1
                    )
                )

                confirm_delete = st.checkbox(
                    f"I understand that {member.get('full_name', 'this member')} "
                    "will be permanently deleted."
                )

                save_button = st.form_submit_button("Save Changes")
                delete_button = st.form_submit_button("Delete Member")

            # SAVE MEMBER CHANGES
            if save_button:

                if (
                    not new_member_id.strip()
                    or not new_name.strip()
                    or not new_email.strip()
                    or not new_role.strip()
                ):
                    st.error(
                        "Membership ID, name, email, and role cannot be empty."
                    )

                else:
                    try:
                        updated_id = new_member_id.strip()

                        duplicate = (
                            supabase.table("members")
                            .select("member_id")
                            .eq("member_id", updated_id)
                            .execute()
                        )

                        if (
                            duplicate.data
                            and updated_id != selected_id
                        ):
                            st.error(
                                "This Membership ID is already in use."
                            )

                        else:
                            (
                                supabase.table("members")
                                .update({
                                    "member_id": updated_id,
                                    "full_name": new_name.strip(),
                                    "email": new_email.strip().lower(),
                                    "role": new_role.strip(),
                                    "department": new_department.strip(),
                                    "status": new_status
                                })
                                .eq("member_id", selected_id)
                                .execute()
                            )

                            changes = []

                            if updated_id != selected_id:
                                changes.append(
                                    f"ID changed from {selected_id} "
                                    f"to {updated_id}"
                                )

                            if new_name.strip() != member.get("full_name"):
                                changes.append("Name updated")

                            if new_email.strip().lower() != member.get("email"):
                                changes.append("Email updated")

                            if new_role.strip() != member.get("role"):
                                changes.append("Role updated")

                            if new_department.strip() != (
                                member.get("department") or ""
                            ):
                                changes.append("Department updated")

                            if new_status != member.get("status", "Active"):
                                changes.append(
                                    f"Status changed to {new_status}"
                                )

                            if changes:
                                log_activity(
                                    "Member Updated",
                                    updated_id,
                                    new_name.strip(),
                                    "; ".join(changes)
                                )

                            st.success(
                                "Member details updated successfully!"
                            )
                            st.rerun()

                    except Exception as e:
                        st.error(
                            f"Could not update member: {e}"
                        )

            # DELETE MEMBER
            if delete_button:

                if confirm_delete:
                    try:
                        log_activity(
                            "Member Deleted",
                            selected_id,
                            member.get("full_name", ""),
                            "Member record deleted by administrator."
                        )

                        (
                            supabase.table("members")
                            .delete()
                            .eq("member_id", selected_id)
                            .execute()
                        )

                        st.success("Member deleted successfully!")
                        st.rerun()

                    except Exception as e:
                        st.error(
                            f"Could not delete member: {e}"
                        )

                else:
                    st.warning(
                        "Please tick the confirmation box before deleting."
                    )

        else:
            st.warning("The selected member could not be found.")

    else:
        st.info("No members available to manage.")

except Exception as e:
    st.error(f"Member management error: {e}")


# --------------------------------------------------
# REGISTER NEW MEMBER
# --------------------------------------------------
st.divider()
st.header("Register New Member")

with st.form("registration_form"):

    full_name = st.text_input("Full Name")
    email = st.text_input("Email Address")
    role = st.text_input("Position / Role")
    department = st.text_input("Department")

    photo = st.file_uploader(
        "Upload Member Photograph",
        type=["jpg", "jpeg", "png"]
    )

    submitted = st.form_submit_button("Register Member")


if submitted:

    if (
        not full_name.strip()
        or not email.strip()
        or not role.strip()
        or photo is None
    ):
        st.error(
            "Please complete all required fields and upload a photograph."
        )

    else:
        try:
            year = datetime.now().year

            existing = (
                supabase.table("members")
                .select("member_id")
                .like("member_id", f"SAI-{year}-%")
                .execute()
            )

            numbers = []

            for item in existing.data or []:
                try:
                    numbers.append(
                        int(item["member_id"].split("-")[-1])
                    )
                except (ValueError, IndexError, KeyError):
                    continue

            next_number = max(numbers, default=0) + 1

            member_id = f"SAI-{year}-{next_number:03d}"

            extension = photo.name.rsplit(".", 1)[-1].lower()

            photo_path = f"{member_id}.{extension}"

            supabase.storage.from_(BUCKET).upload(
                photo_path,
                photo.getvalue(),
                {"content-type": photo.type}
            )

            photo_url = supabase.storage.from_(BUCKET).get_public_url(
                photo_path
            )

            member_data = {
                "member_id": member_id,
                "full_name": full_name.strip(),
                "email": email.strip().lower(),
                "role": role.strip(),
                "department": department.strip(),
                "photo_path": photo_url
            }

            (
                supabase.table("members")
                .insert(member_data)
                .execute()
            )

            log_activity(
                "Member Registered",
                member_id,
                full_name.strip(),
                f"Role: {role.strip()}; "
                f"Department: {department.strip()}"
            )

            st.success("Member registered successfully!")
            st.write("Membership ID:", member_id)

        except Exception as e:
            st.error(f"Registration failed: {e}")


# --------------------------------------------------
# MEMBER SEARCH
# --------------------------------------------------
st.divider()
st.header("Find a Member")

search_id = st.text_input("Enter Membership ID")

if st.button("Search Member"):

    try:
        result = (
            supabase.table("members")
            .select("*")
            .eq("member_id", search_id.strip())
            .execute()
        )

        if result.data:

            member = result.data[0]

            st.success("Member found!")

            if member.get("photo_path"):
                st.image(
                    member["photo_path"],
                    width=180
                )

            st.subheader(member.get("full_name", ""))

            st.write(
                "Membership ID:",
                member.get("member_id", "")
            )

            st.write(
                "Role:",
                member.get("role", "")
            )

            st.write(
                "Department:",
                member.get("department") or "Not specified"
            )

            st.write(
                "Email:",
                member.get("email", "")
            )

            st.write(
                "Status:",
                member.get("status", "Active")
            )

            # --------------------------------------------------
            # VERIFICATION QR CODE
            # --------------------------------------------------
            app_url = st.secrets["APP_URL"].rstrip("/")

            verification_url = (
                f"{app_url}/?verify={member['member_id']}"
            )

            qr = qrcode.make(verification_url)

            # --------------------------------------------------
            # CREATE VERTICAL ID CARD
            # --------------------------------------------------
            card = Image.new(
                "RGB",
                (750, 1200),
                "#101B35"
            )

            draw = ImageDraw.Draw(card)

            white = "#FFFFFF"
            silver = "#B8C5D8"

            # CARD BORDER
            draw.rounded_rectangle(
                (25, 25, 725, 1175),
                radius=35,
                outline=silver,
                width=5
            )

            # LOGO
            try:
                logo = Image.open("logo.jpg").convert("RGBA")
                logo.thumbnail((100, 100))
                card.paste(logo, (325, 65), logo)

            except Exception as e:
                st.error(f"Logo could not be loaded: {e}")
                st.stop()

            # HEADER
            draw.text(
                (375, 190),
                "SEVENTEEN AI",
                fill=white,
                font=get_font(48),
                anchor="mm"
            )

            draw.text(
                (375, 245),
                "TOGETHER  WE  GROW",
                fill=silver,
                font=get_font(20),
                anchor="mm"
            )

            draw.line(
                (90, 290, 660, 290),
                fill=silver,
                width=3
            )

            # MEMBER PHOTOGRAPH
            try:
                response = requests.get(
                    member["photo_path"],
                    timeout=20
                )
                response.raise_for_status()

                photo_image = Image.open(
                    io.BytesIO(response.content)
                ).convert("RGB")

                photo_image = ImageOps.fit(
                    photo_image,
                    (300, 320)
                )

                card.paste(
                    photo_image,
                    (225, 320)
                )

            except Exception as e:
                st.error(
                    f"Could not load member photograph: {e}"
                )
                st.stop()

            # MEMBER NAME
            draw.text(
                (375, 680),
                member.get("full_name", ""),
                fill=white,
                font=get_font(34),
                anchor="mm"
            )

            # ROLE
            draw.text(
                (375, 745),
                "POSITION / ROLE",
                fill=silver,
                font=get_font(20),
                anchor="mm"
            )

            draw.text(
                (375, 785),
                member.get("role", ""),
                fill=white,
                font=get_font(26),
                anchor="mm"
            )

            # DEPARTMENT
            draw.text(
                (375, 845),
                "DEPARTMENT",
                fill=silver,
                font=get_font(20),
                anchor="mm"
            )

            draw.text(
                (375, 885),
                member.get("department") or "Not specified",
                fill=white,
                font=get_font(25),
                anchor="mm"
            )

            # MEMBERSHIP ID
            draw.text(
                (375, 940),
                "MEMBERSHIP ID",
                fill=silver,
                font=get_font(20),
                anchor="mm"
                )

            draw.text(
                (375, 980),
                member.get("member_id", ""),
                fill=white,
                font=get_font(27),
                anchor="mm"
            )

            # QR CODE
            qr_image = qr.convert("RGB").resize((145, 145))

            card.paste(
                qr_image,
                (303, 1010)
            )

            draw.text(
                (375, 1150),
                "SCAN TO VERIFY",
                fill=silver,
                font=get_font(18),
                anchor="mm"
            )

            # DISPLAY DIGITAL ID CARD
            st.divider()

            st.subheader("SEVENTEEN AI Digital ID Card")

            st.image(
                card,
                use_container_width=True
            )

            # DOWNLOAD PNG
            png_buffer = io.BytesIO()

            card.save(
                png_buffer,
                format="PNG"
            )

            st.download_button(
                "Download ID Card (PNG)",
                data=png_buffer.getvalue(),
                file_name=f"{member['member_id']}_ID.png",
                mime="image/png"
            )

            # DOWNLOAD PDF
            pdf_buffer = io.BytesIO()

            card.save(
                pdf_buffer,
                format="PDF",
                resolution=150
            )

            st.download_button(
                "Download ID Card (PDF)",
                data=pdf_buffer.getvalue(),
                file_name=f"{member['member_id']}_ID.pdf",
                mime="application/pdf"
            )

        else:
            st.error("Member not found.")

    except Exception as e:
        st.error(f"An error occurred: {e}")


# --------------------------------------------------
# ACTIVITY LOGS
# --------------------------------------------------
st.divider()
st.header("System Activity Logs")

st.caption(
    "Review administrative actions performed in the membership system."
)

try:
    logs_result = (
        supabase.table("activity_logs")
        .select("*")
        .order("created_at", desc=True)
        .limit(200)
        .execute()
    )

    logs = logs_result.data or []

    if logs:

        action_options = ["All Actions"] + sorted({
            log.get("action", "Unknown")
            for log in logs
        })

        selected_action = st.selectbox(
            "Filter by action",
            action_options
        )

        filtered_logs = logs

        if selected_action != "All Actions":
            filtered_logs = [
                log for log in logs
                if log.get("action") == selected_action
            ]

        st.metric(
            "Recorded Activities",
            len(logs)
        )

        display_logs = []

        for log in filtered_logs:
            display_logs.append({
                "Action": log.get("action", ""),
                "Membership ID": log.get("member_id", ""),
                "Member Name": log.get("member_name", ""),
                "Details": log.get("details", ""),
                "Performed By": log.get("performed_by", "Admin"),
                "Date": log.get("created_at", "")
            })

        st.dataframe(
            display_logs,
            use_container_width=True,
            hide_index=True
        )

    else:
        st.info("No activities have been recorded yet.")

except Exception as e:
    st.error(f"Could not load activity logs: {e}")
    
 
