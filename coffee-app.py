"""
Name:        Eddie Anniballi, Ben Leaton, Sophia McLaughlin, Itsabella Castillo, Alondra Samaniego
CS230:       Section 3
Data:        Manhattan Coffee Shop Violations (manhattan_coffee_shop_violations.csv)
URL:         coffee-app-group3.streamlit.app

Description:
App for coffee drinkers in Manhattan who care about cleanliness. Home explains
what inspection scores mean, then 3 pages answer our questions:
  Q1. Which shops in <zip code> scored lower than <score threshold>? (table + bar chart)
  Q2. What are the top <number> coffee shops in <zip code> with the most pests? (table + bar chart)
  Q3. For <zip code>, where are the shops with <violation code>? (pydeck map)

AI’s used:   Claude (Anthropic) and ChatGPT (OpenAI)
"""

#[DEPLOY] IDENTIFY & EXPLAIN
# DATA_FILE is just a file name, not a full path from our laptop, because the
# server does not have our folders. The CSV and the image have to be in the repo
# next to this file so the app can find them.
# requirements.txt lists streamlit, pandas, matplotlib and pydeck. The server
# starts with no packages, so without it the app crashes on the first import.
# Problem we ran into: renaming our main file broke the app. Streamlit finds an
# app by its repo and file name, so we had to delete the app, rename the file,
# and deploy again.

import streamlit as st
import pandas as pd
import pydeck as deck
import matplotlib.pyplot as pyplot

DATA_FILE = "manhattan_coffee_shop_violations.csv"

st.set_page_config(
    page_title="Manhattan Coffee Shop Safety Explorer",
    page_icon="☕",
    layout="wide",
)

#[STR_CLEAN] AUGMENT
# We added .strip(), .title(), .replace(), .split(), and .join() to the AI's
# output to fix extra spaces and capitalization in shop names and addresses, so
# the tables and dropdowns look cleaner.
# Example: "CLAUDIA'S" -> strip() -> title() gives "Claudia'S" -> replace("'S", "'s")
# gives "Claudia's".
# Example: "WEST   32 STREET" -> split() gives ["WEST", "32", "STREET"] ->
# join(" ") gives "WEST 32 STREET" -> title() gives "West 32 Street".
@st.cache_data
def load_data():
    """Read the violations CSV and return one cleaned DataFrame."""
    df = pd.read_csv(DATA_FILE)

    # Drop rows we can't use for any question.
    df = df.dropna(subset=["camis", "dba", "inspection_date", "zipcode"])

    # Names are stored in capitals. title() makes them readable, but it also
    # capitalizes the letter after an apostrophe, turning "CLAUDIA'S" into
    # "Claudia'S", so the replace puts that s back down.
    df["shop_name"] = df["dba"].str.strip().str.title().str.replace("'S", "'s")

    # Street names have runs of extra spaces ("WEST   32 STREET").
    # split() breaks on whitespace, join() puts it back with single spaces.
    df["street_clean"] = df["street"].fillna("").str.split().str.join(" ").str.title()
    df["address"] = (df["building"].fillna("") + " " + df["street_clean"]).str.strip()

    # Zip arrives as a float (10001.0). int drops the decimal, str makes it a
    # label - a zip code is a name, not a number we do math on.
    df["zipcode"] = df["zipcode"].astype(int).astype(str)

    # Real dates, so we can sort inspections and find each shop's latest one.
    df["inspection_date"] = pd.to_datetime(df["inspection_date"])

    # A few rows store 0 for the coordinates, which would plot in the ocean.
    df.loc[df["latitude"] == 0, "latitude"] = None
    df.loc[df["longitude"] == 0, "longitude"] = None

    return df

@st.cache_data
def score_stats(df):
    """Inspection scores, one row per inspection instead of one per violation."""
    # A shop cited 8 times in one visit would otherwise count that visit's
    # score 8 times, which drags the averages up. camis + date identifies
    # one inspection.
    graded = df.dropna(subset=["score"])
    return graded.drop_duplicates(subset=["camis", "inspection_date"])["score"]

# ---------------------------------------------------------------------------
# NEW CODE FOR THE PAGES (everything above this is Eddie's code, unchanged)
# ---------------------------------------------------------------------------

#[DICT_DRIVEN] IDENTIFY & EXPLAIN
# We added three dictionaries to keep the app's information in one place.
# PEST_CODES stores each pest code's label and chart color, GRADE_COLORS gives each
# inspection grade a bar color, and SEVERITY_COLORS gives each map dot a color based
# on how severe the violation is. Each value is written once and reused in several
# functions, so updating it is easy.
# Example: a row with violation_code "04L" -> PEST_CODES["04L"]["label"] is "Mice"
# and ["color"] is "#8e44ad", so its bar in the pest chart is purple. Adding a
# fifth pest would only be one new line in PEST_CODES.
PEST_CODES = {
    "04K": {"label": "Rats", "color": "#6b4f3a"},
    "04L": {"label": "Mice", "color": "#8e44ad"},
    "04M": {"label": "Roaches", "color": "#c0392b"},
    "04N": {"label": "Flies", "color": "#e67e22"},
}

# bar colors for each grade in the Q1 chart
GRADE_COLORS = {
    "A": "#2e8b57",
    "B": "#f1c40f",
    "C": "#c0392b",
    "N": "#7f8c8d",
    "Z": "#5d6d7e",
    "Not Graded": "#bdc3c7",
}

# map dot colors by how bad the violation is [red, green, blue, opacity]
SEVERITY_COLORS = {
    "Critical": [200, 30, 30, 200],
    "Not Critical": [255, 150, 0, 200],
    "Not Applicable": [120, 120, 120, 200],
}

# pages in the sidebar menu. to add a page, add it here and add an elif at the bottom
PAGES = ["Home", "Q1: Clean shops by score", "Q2: Most pests", "Q3: Violation map"]

def get_date_only(timestamp):
    """Turns a timestamp like 2026-10-26 00:00:00 into just '2026-10-26'."""
    return str(timestamp)[:10]

def shorten(text, max_length=70):
    """Cuts long violation descriptions down so they fit in the dropdown."""
    if len(text) > max_length:
        return text[:max_length] + "..."
    return text

def prep_for_pages(df):
    """Adds the extra columns the 3 pages need and returns the df."""
    # blank grade means no letter was posted at that inspection
    df.loc[df["grade"].isna(), "grade"] = "Not Graded"
    # some rows have no violation at all (clean inspection)
    df.loc[df["violation_code"].isna(), "violation_code"] = "None"
    df.loc[df["violation_description"].isna(), "violation_description"] = "No violations recorded"
    df["date"] = df["inspection_date"].apply(get_date_only)
    df["short_desc"] = df["violation_description"].apply(shorten)
    return df

#[REUSE_FUNC] AUGMENT
# zip_picker is used on every question page to pick a zip code. We added a label
# parameter with the default "Pick a zip code:". Q1 and Q2 pass their own labels,
# and Q3 uses the default. One function means a change only happens in one place,
# and the labels keep each page's widget unique.
def zip_picker(df, label="Pick a zip code:"):
    """Zip code dropdown for one page. Returns the zip they picked as a string."""
    # each page passes its own label so each page gets its own dropdown
    zip_list = sorted(df["zipcode"].unique())
    return st.selectbox(label, zip_list)

def calc_mean(values):
    """Average of a list using a loop, same idea as calcMean in Program 6-4."""
    total = 0
    for value in values:
        total += value
    return total / len(values)

def latest_inspections(df):
    """One row per shop, its most recent inspection that has a score."""
    # the file has one row per violation so shops show up a bunch of times
    scored = df[df["score"].notna()]
    scored = scored.sort_values("inspection_date", ascending=False)
    return scored.drop_duplicates(subset="camis")

def make_table(data, columns):
    """Builds a clean table from a dict of {column name: header to show}."""
    table = {}
    for col, header in columns.items():
        table[header] = data[col].tolist()
    return pd.DataFrame(table, index=range(1, len(data) + 1))

# ---------------------------------------------------------------------------
# Q1: Which shops in <zip code> scored lower than <score threshold>?
# ---------------------------------------------------------------------------
def shops_under_score(latest, zip_code, max_score):
    """Q1 filter. Shops in that zip with a latest score lower than max_score, best first."""
    matches = latest[(latest["zipcode"] == zip_code) & (latest["score"] < max_score)]
    return matches.sort_values(["score", "shop_name"], ascending=[True, True])

def grade_chart(matches, zip_code, max_score):
    """Makes the bar chart for Q1. Counts the matching shops per grade and shows the chart."""
    labels = []
    counts = []
    colors = []
    for grade in GRADE_COLORS:
        count = len(matches[matches["grade"] == grade])
        if count > 0:   # skip grades nobody has
            labels.append(grade)
            counts.append(count)
            colors.append(GRADE_COLORS[grade])

    chart_data = pd.DataFrame({"Shops": counts}, index=labels)
    # streamlit needs a figure to show, so we make one and draw the pandas chart on it
    fig, ax = pyplot.subplots()
    chart_data["Shops"].plot(kind="bar", ax=ax, color=colors)
    pyplot.title(f"Grades of the {len(matches)} shops in {zip_code} with a score under {max_score}")
    pyplot.xlabel("Grade at latest inspection")
    pyplot.ylabel("Number of shops")
    st.pyplot(fig)
    pyplot.close(fig)   # close it so old charts don't pile up every time the page reruns

def show_q1(df):
    """Q1 page. Zip + score slider, then the table and grade chart."""
    st.write("## Q1: Which shops in your zip code scored lower than your threshold?")
    st.write("Lower scores are better. We use each shop's most recent inspection.")

    zip_code = zip_picker(df, "Q1 zip code (type to search):")
    max_score = st.slider("Show shops with a score lower than:", 0, 100, 14)
    latest = latest_inspections(df)
    zip_shops = latest[latest["zipcode"] == zip_code]
    matches = shops_under_score(latest, zip_code, max_score)

    #[INPUT_CHECK] IDENTIFY & EXPLAIN
    # We added checks to each question so the app handles empty results or no
    # selection. Instead of showing an empty table or map, the user sees a message
    # explaining what happened. Q1 checks for no scored shops and no shops under the
    # slider score, Q2 checks for no pest citations and fewer shops than the slider
    # asked for, and Q3 checks for no violations, no code picked, and missing
    # coordinates, plus a try/except around the map.
    # Example: Q1, zip 10003, slider at 0 -> no shop scores below 0 -> the elif branch
    # shows "No shops in 10003 scored lower than 0. The best score here is 2, try
    # going above that."
    if len(zip_shops) == 0:
        st.write("No shops in " + zip_code + " have a scored inspection yet. Try another zip.")
    elif len(matches) == 0:
        st.write("No shops in " + zip_code + " scored lower than " + str(max_score) +
                 ". The best score here is " + str(int(min(zip_shops["score"].tolist()))) + ", try going above that.")
    else:
        st.write(f"**{len(matches)} of {len(zip_shops)}** scored shops in {zip_code} are under {max_score}.")
        st.write(make_table(matches, {"shop_name": "Shop", "address": "Address", "score": "Score",
                                      "grade": "Grade", "date": "Last inspected"}))
        grade_chart(matches, zip_code, max_score)

# ---------------------------------------------------------------------------
# Q2: What are the top <number> coffee shops in <zip code> with the most pests?
# ---------------------------------------------------------------------------
#[AI_REWRITE] REVISE / REWRITE
# The AI's count_pests used four separate dictionaries and then took them apart
# into column lists to build the table. We rewrote it so one dictionary holds each
# shop's finished row, and the list of those rows becomes the DataFrame directly.
# This cut the function from 28 lines to 14 and is easier for us to follow.
def count_pests(pest_rows):
    """Counts pest citations per shop. Returns a df, one row per shop."""
    # Step 1: Create dictionary. The key is the shop's id, the value is that
    # shop's finished table row, one key per column.
    shops = {}

    # Step 2: iterrows() walks the table row by row. It gives back the
    # row index and the row's data; we only need the data.
    for index, row in pest_rows.iterrows():
        shop_id = row.camis

        # first time we see a shop, start its row with every pest at 0, reading
        # the four names from PEST_CODES so they are not typed out twice
        if shop_id not in shops:
            shops[shop_id] = {"shop_name": row.shop_name,
                              "address": row.address,
                              "total": 0}
            for code in PEST_CODES:
                shops[shop_id][PEST_CODES[code]["label"]] = 0

        # Step 3: count this citation once in the total, once under its pest
        label = PEST_CODES[row.violation_code]["label"]
        shops[shop_id]["total"] += 1
        shops[shop_id][label] += 1

    # Step 4: every value is already a finished row, so the list of them is the
    # table. No taking the dictionaries apart column by column.
    return pd.DataFrame(list(shops.values()))

def pest_chart(top_shops, zip_code):
    """Makes the stacked bar chart for Q2, one bar per shop split by pest type."""
    labels = []
    colors = []
    for code in PEST_CODES:
        labels.append(PEST_CODES[code]["label"])
        colors.append(PEST_CODES[code]["color"])

    # sort low to high so the shop with the most pests ends up on top of a barh chart
    top_shops = top_shops.sort_values("total", ascending=True)

    # name + address on each bar since chains show up more than once
    bar_names = []
    for index, row in top_shops.iterrows():
        bar_names.append(row["shop_name"] + "\n" + row["address"])

    # one column per pest type, one row per shop
    chart_dict = {}
    for label in labels:
        chart_dict[label] = top_shops[label].tolist()
    chart_data = pd.DataFrame(chart_dict, index=bar_names)

    fig, ax = pyplot.subplots()
    chart_data.plot(kind="barh", stacked=True, ax=ax, color=colors)
    pyplot.title(f"Top {len(top_shops)} shops in {zip_code} by pest citations")
    pyplot.xlabel("Number of pest citations (all inspections)")
    pyplot.ylabel("Shop")
    pyplot.legend(bbox_to_anchor=(1.05, 1))   # moves the legend outside the chart like the ch 16 slides
    st.pyplot(fig)
    pyplot.close(fig)

def show_q2(df):
    """Q2 page. Zip + how many shops, then the pest table and chart."""
    st.write("## Q2: Which shops in your zip code had the most pests?")
    st.write("Pests here means these violation codes only: **04K** rats, **04L** mice, "
             "**04M** roaches, **04N** flies. Counts are citations across all inspections.")

    zip_code = zip_picker(df, "Q2 zip code (type to search):")
    top_n = st.slider("Number of shops to show:", 1, 10, 5)
    pest_rows = df[(df["zipcode"] == zip_code) & (df["violation_code"].isin(PEST_CODES.keys()))]
    counts = count_pests(pest_rows)

    if len(counts) == 0:
        st.write("No shops in " + zip_code + " were cited for pests.")
        return

    counts = counts.sort_values(["total", "shop_name"], ascending=[False, True])
    top_shops = counts[:top_n]
    if len(top_shops) < top_n:
        st.write("Only " + str(len(top_shops)) + " shops in " + zip_code + " had pest citations.")

    columns = {"shop_name": "Shop", "address": "Address", "total": "Pest citations"}
    for code in PEST_CODES:
        columns[PEST_CODES[code]["label"]] = PEST_CODES[code]["label"]
    st.write(make_table(top_shops, columns))
    pest_chart(top_shops, zip_code)

# ---------------------------------------------------------------------------
# Q3: For <zip code>, where are the shops with <violation code>?
# ---------------------------------------------------------------------------
def violation_options(zip_rows):
    """Dropdown labels like '04L - Evidence of mice...' for codes cited in that zip."""
    codes = zip_rows[zip_rows["violation_code"] != "None"]
    codes = codes.sort_values("violation_code").drop_duplicates(subset="violation_code")
    code_list = codes["violation_code"].tolist()
    desc_list = codes["short_desc"].tolist()
    #[LIST_COMP] IDENTIFY & EXPLAIN
    # The list comprehension in violation_options() builds the Q3 dropdown choices. It
    # goes through the list of codes and the list of short descriptions and joins each
    # pair into one string, so the user sees what each code means.
    # Example: for zip 10003 the first code is "02B", so the first choice becomes
    # "02B - Hot TCS food item not held at or above 140 °F."
    return [code_list[i] + " - " + desc_list[i] for i in range(len(code_list))]

def show_map(map_rows):
    """Draws the pydeck map for Q3, dots colored by severity with hover info."""
    # build the map data from lists (like Program 10-1) so we don't change map_rows
    map_data = {"lat": [], "lon": [], "color": [], "shop": [], "address": [],
                "code": [], "desc": [], "severity": [], "date": []}
    for index, row in map_rows.iterrows():
        map_data["lat"].append(row["latitude"])
        map_data["lon"].append(row["longitude"])
        # if the severity is something we don't have a color for, just use gray
        if row["critical_flag"] in SEVERITY_COLORS:
            map_data["color"].append(SEVERITY_COLORS[row["critical_flag"]])
        else:
            map_data["color"].append(SEVERITY_COLORS["Not Applicable"])
        map_data["shop"].append(row["shop_name"])
        map_data["address"].append(row["address"])
        map_data["code"].append(row["violation_code"])
        map_data["desc"].append(row["short_desc"])
        map_data["severity"].append(row["critical_flag"])
        map_data["date"].append(row["date"])
    map_df = pd.DataFrame(map_data)

    # center the map on the average spot of all the dots
    view = deck.ViewState(latitude=calc_mean(map_data["lat"]), longitude=calc_mean(map_data["lon"]), zoom=14)
    layer = deck.Layer("ScatterplotLayer", data=map_df, get_position="[lon, lat]",
                       get_fill_color="color", get_radius=25, radius_min_pixels=6, pickable=True)
    tooltip = {"html": "<b>{shop}</b><br/>{address}<br/><b>{code}</b>: {desc}<br/>"
                       "Severity: {severity}<br/>Last cited: {date}"}
    st.pydeck_chart(deck.Deck(layers=[layer], initial_view_state=view, tooltip=tooltip, map_style="road"))

def show_q3(df):
    """Q3 page. Zip + violation codes, then the map."""
    st.write("## Q3: Where are the shops in your zip code with a certain violation?")
    st.write("Each dot is a shop cited for that violation at least once. Hover for details. "
             "Red = critical, orange = not critical, gray = not applicable.")

    zip_code = zip_picker(df)
    zip_rows = df[df["zipcode"] == zip_code]
    options = violation_options(zip_rows)

    if len(options) == 0:
        st.write("No violations recorded in " + zip_code + ".")
        return

    chosen = st.multiselect("Violation code(s):", options)
    if len(chosen) == 0:
        st.write("Pick at least one violation code to see the map.")
        return

    chosen_codes = [label.split(" - ")[0] for label in chosen]
    matches = zip_rows[zip_rows["violation_code"].isin(chosen_codes)]
    # one dot per shop per code, keep the most recent one
    matches = matches.sort_values("inspection_date", ascending=False)
    matches = matches.drop_duplicates(subset=["camis", "violation_code"])
    map_rows = matches[matches["latitude"].notna() & matches["longitude"].notna()]

    if len(map_rows) == 0:
        st.write("None of these shops have map coordinates in the data.")
        return
    if len(map_rows) < len(matches):
        st.write(str(len(matches) - len(map_rows)) + " shop(s) left off the map, no coordinates.")

    try:
        show_map(map_rows)
    except:
        st.write("Couldn't draw the map. Check that pydeck is installed.")

st.title("☕ Manhattan Coffee Shop Health & Safety Explorer")

df = load_data()
scores = score_stats(df)

df = prep_for_pages(df)

# sidebar navigator, it stays on every page
st.sidebar.write("## Menu")
page = st.sidebar.radio("Go to:", PAGES)

if page == "Home":
    # who the app is for (the rubric grades a clear intended user + purpose)
    st.write("This app is for coffee drinkers who live in, work in, or visit Manhattan and want to "
             "check how clean a shop is before they buy. Use the menu on the left to pick a question.")
    st.image("coffee_shop.jpg", width=450)
    st.subheader("What a score actually means")

    st.markdown(
        "**A score is violation points, so higher is worse.** Each problem an "
        "inspector cites adds points, and more dangerous conditions add more. "
        "**0-13 is an A, 14-27 a B, 28 or more a C.**"
    )

    c1, c2, c3, c4, c5 = st.columns(5)
    c1.metric("Lowest", int(scores.min()))
    c2.metric("25% scored under", int(scores.quantile(0.25)))
    c3.metric("Median", int(scores.median()))
    c4.metric("75% scored under", int(scores.quantile(0.75)))
    c5.metric("Highest", int(scores.max()))
    st.caption(
        f"Based on {len(scores):,} graded inspections. 81% scored in the A range, "
        "so a shop at 20 points is worse than about 85% of them."
    )
    with st.expander("Why do some shops show Z, N, or no grade?"):
        st.markdown(
            """
            - **Z** - grade pending. Scored 14+ on both the first inspection and the
             re-inspection, and is contesting it at a hearing.
            - **N** - not yet graded. Scored, but no letter posted yet.
            - **Blank** - no grade was posted for that inspection. Not the same as clean.
            """
            )
elif page == "Q1: Clean shops by score":
    show_q1(df)
elif page == "Q2: Most pests":
    show_q2(df)
elif page == "Q3: Violation map":
    show_q3(df)
