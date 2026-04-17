import streamlit as st
import pandas as pd
import folium
from streamlit_folium import st_folium
from folium.plugins import Fullscreen
from math import radians, sin, cos, sqrt, atan2

# -------------------------
# SESSION STATE
# -------------------------
if "selected_employee" not in st.session_state:
    st.session_state.selected_employee = "All"

if "selected_project" not in st.session_state:
    st.session_state.selected_project = "All"

# -------------------------
# PAGE CONFIG
# -------------------------
st.set_page_config(layout="wide", page_title="Geo Attendance Dashboard")

# -------------------------
# UI DESIGN
# -------------------------
st.markdown("""
<style>
.stApp { background-color: #0f172a; color: white; }
section[data-testid="stSidebar"] { background-color: #111827; }
.metric-card {
    background: #1e293b;
    padding: 18px;
    border-radius: 12px;
    text-align: center;
}
</style>
""", unsafe_allow_html=True)

st.markdown("<h1 style='text-align:center;'>📍 Geo Attendance Dashboard</h1>", unsafe_allow_html=True)

# -------------------------
# REFERENCE LOCATIONS
# -------------------------
reference_locations = [
    {"name": "PIU Office", "lat": 26.74465405783121, "lon": 88.44508862462989},
    {"name": "Lasa office Jalpaiguri", "lat": 26.526668029959204, "lon": 88.71205584994527},
    {"name": "Lasa office Alipurduar", "lat": 26.49704830313148, "lon": 89.53431533638947},
    {"name": "L.N. Malviya Office Islampur", "lat": 26.259517382574106, "lon": 88.18668999577814},
]

# -------------------------
# DISTANCE FUNCTION
# -------------------------
def calculate_distance(lat1, lon1, lat2, lon2):
    R = 6371
    dlat = radians(lat2 - lat1)
    dlon = radians(lon2 - lon1)
    a = sin(dlat/2)**2 + cos(radians(lat1)) * cos(radians(lat2)) * sin(dlon/2)**2
    c = 2 * atan2(sqrt(a), sqrt(1-a))
    return round(R * c, 2)

# -------------------------
# FILE UPLOAD
# -------------------------
uploaded_file = st.file_uploader("📂 Upload Attendance File", type=["csv", "xlsx", "xls"])

if uploaded_file is not None:

    df = pd.read_csv(uploaded_file) if uploaded_file.name.endswith(".csv") else pd.read_excel(uploaded_file)
    df.columns = df.columns.str.strip()

    # -------------------------
    # CLEANING
    # -------------------------
    df.replace(["'-", "-", "", " "], pd.NA, inplace=True)

    if "Check Out Latitude & Check Out Longitude" in df.columns:
        df[["Check Out Latitude", "Check Out Longitude"]] = df[
            "Check Out Latitude & Check Out Longitude"
        ].astype(str).str.split(",", expand=True)

    df['Date'] = pd.to_datetime(df['Date'], errors='coerce')

    df["Check Out Time"].fillna("18:00:00", inplace=True)
    df["Check In Time"] = pd.to_datetime(df["Check In Time"], errors="coerce")
    df["Check Out Time"] = pd.to_datetime(df["Check Out Time"], errors="coerce")

    df["Total Working Hours"] = (
        (df["Check Out Time"] - df["Check In Time"]).dt.total_seconds() / 3600
    ).fillna(8)

    for col in ["Check In Latitude","Check In Longitude","Check Out Latitude","Check Out Longitude"]:
        df[col] = pd.to_numeric(df[col], errors='coerce')

    df["Check Out Latitude"].fillna(df["Check In Latitude"], inplace=True)
    df["Check Out Longitude"].fillna(df["Check In Longitude"], inplace=True)

    df = df.dropna(subset=["Check In Latitude","Check In Longitude"])

    # -------------------------
    # TOP FILTERS
    # -------------------------
    st.markdown("### 🎯 Quick Filters")

    colA, colB = st.columns(2)

    emp_list = ["All"] + sorted(df["Employee Name"].dropna().unique().tolist())
    proj_list = ["All"] + sorted(df["Project Name"].dropna().unique().tolist())

    with colA:
        selected_employee = st.selectbox("👤 Employee", emp_list, index=emp_list.index(st.session_state.selected_employee))
        st.session_state.selected_employee = selected_employee

    with colB:
        selected_project = st.selectbox("🏗️ Project", proj_list, index=proj_list.index(st.session_state.selected_project))
        st.session_state.selected_project = selected_project

    # -------------------------
    # SIDEBAR FILTERS
    # -------------------------
    st.sidebar.markdown("## 🔍 Filters")

    project = st.sidebar.multiselect("Project", df["Project Name"].unique(), default=df["Project Name"].unique())
    employee = st.sidebar.multiselect("Employee", df["Employee Name"].unique(), default=df["Employee Name"].unique())
    date_range = st.sidebar.date_input("Date Range", [df["Date"].min(), df["Date"].max()])

    # -------------------------
    # FILTER LOGIC
    # -------------------------
    filtered_df = df[
        (df["Project Name"].isin(project)) &
        (df["Employee Name"].isin(employee)) &
        (df["Date"] >= pd.to_datetime(date_range[0])) &
        (df["Date"] <= pd.to_datetime(date_range[1]))
    ]

    if selected_employee != "All":
        filtered_df = filtered_df[filtered_df["Employee Name"] == selected_employee]

    if selected_project != "All":
        filtered_df = filtered_df[filtered_df["Project Name"] == selected_project]

    # -------------------------
    # KPI
    # -------------------------
    st.markdown("### 📊 Overview")

    avg_hours = filtered_df["Total Working Hours"].mean()

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Total Records", len(filtered_df))
    c2.metric("Employees", filtered_df['Employee Name'].nunique())
    c3.metric("Projects", filtered_df['Project Name'].nunique())
    c4.metric("Avg Hours", round(avg_hours,2) if not pd.isna(avg_hours) else 0)

    # -------------------------
    # MAP
    # -------------------------
    st.markdown("### 📍 Employee Live Location")

    if not filtered_df.empty:

        center_lat = filtered_df.iloc[0]["Check In Latitude"]
        center_lon = filtered_df.iloc[0]["Check In Longitude"]

        m = folium.Map(location=[center_lat, center_lon], zoom_start=10)
        Fullscreen(position="topright").add_to(m)

        for loc in reference_locations:
            folium.Marker([loc["lat"], loc["lon"]], popup=loc["name"],
                          icon=folium.Icon(color="black")).add_to(m)

        for _, row in filtered_df.iterrows():

            lat = row["Check Out Latitude"]
            lon = row["Check Out Longitude"]

            if pd.isna(lat) or pd.isna(lon):
                lat = row["Check In Latitude"]
                lon = row["Check In Longitude"]

            if pd.isna(lat):
                continue

            # nearest office
            nearest_name, nearest_distance = "", 999
            for loc in reference_locations:
                d = calculate_distance(lat, lon, loc["lat"], loc["lon"])
                if d < nearest_distance:
                    nearest_distance, nearest_name = d, loc["name"]

            # format values
            date_val = row["Date"].strftime("%d %b %Y") if pd.notna(row["Date"]) else "N/A"
            in_time = row["Check In Time"].strftime("%H:%M") if pd.notna(row["Check In Time"]) else "--"
            out_time = row["Check Out Time"].strftime("%H:%M") if pd.notna(row["Check Out Time"]) else "--"

            project_name = str(row['Project Name']).replace(
                "Supervision Consultancy Service for", ""
            ).strip()

            hours = row["Total Working Hours"]

            # popup card
            popup_html = f"""
            <div style="width:260px;background:#1e293b;color:white;border-radius:12px;padding:12px;">
                <b>👤 {row['Employee Name']}</b><br>
                <small>📅 {date_val}</small><br><br>
                🏗️ {project_name}<br><br>
                <span style="color:#22c55e;">🟢 IN {in_time}</span> &nbsp;
                <span style="color:#ef4444;">🔴 OUT {out_time}</span><br>
                ⏱️ {round(hours,2)} hrs<br><br>
                📍 {nearest_name} ({nearest_distance} km)
            </div>
            """

            folium.Marker(
                [lat, lon],
                popup=folium.Popup(popup_html, max_width=300),
                icon=folium.Icon(color="green", icon="user", prefix="fa")
            ).add_to(m)

        st_folium(m, width=1200, height=520)

    st.dataframe(filtered_df, use_container_width=True)

else:
    st.info("📂 Upload file to start")