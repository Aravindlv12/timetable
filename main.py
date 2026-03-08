from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from fastapi.staticfiles import StaticFiles
import json
import os
import re
import json


app = FastAPI()

templates = Jinja2Templates(directory="templates")
app.mount("/static", StaticFiles(directory="static"), name="static")


# -------------------------
# Helper functions
# -------------------------
def get_config():
    with open("config.json") as f:
        return json.load(f)
def get_filename(year, section):
    return f"timetable-{year[0]}-{section.lower()}.json"

def get_faculty_filename(year, section):
    return f"faculty-{year[0]}-{section.lower()}.json"

def load_timetable(year, section):

    filename = get_filename(year, section)

    if os.path.exists(filename):
        with open(filename, "r") as f:
            return json.load(f)

    return {}

def save_timetable(year, section, timetable):

    filename = get_filename(year, section)

    with open(filename, "w") as f:
        json.dump(timetable, f, indent=4)

def load_faculty(year, section):

    filename = get_faculty_filename(year, section)

    if os.path.exists(filename):
        with open(filename, "r") as f:
            return json.load(f)

    return []

def save_faculty(year, section, data):

    filename = get_faculty_filename(year, section)

    with open(filename, "w") as f:
        json.dump(data, f, indent=4)

def get_existing_timetables():

    pattern = re.compile(r"timetable-(\d)-([a-z])\.json")

    result = []

    for f in os.listdir("."):

        m = pattern.match(f)

        if m:

            year_map = {"1": "1st", "2": "2nd", "3": "3rd"}

            year = year_map.get(m.group(1))
            section = m.group(2).upper()

            if year and section:
                result.append({"year": year, "section": section})

    return result

# -------------------------
# Routes
# -------------------------

@app.get("/", response_class=HTMLResponse)
async def home(request: Request):

    existing = get_existing_timetables()
    config = get_config()
    return templates.TemplateResponse(
        "index.html",
        {
            "request": request,
            "years": config["years"],
            "sections": config["sections"],
            "existing_timetables": existing
        }
    )

# -------------------------
# Create Page
# -------------------------
@app.get("/create", response_class=HTMLResponse)
async def create_page(request: Request, year: str = "1st", section: str = "A"):

    config = get_config()

    days = config["days"]
    periods = config["periods"]
    years = config["years"]
    sections = config["sections"]
    year_subjects = config["year_subjects"]
    faculty_per_class = config["faculty_per_class"]

    timetable = load_timetable(year, section)
    faculty_data = load_faculty(year, section)

    subjects = year_subjects.get(year, [])

    if not faculty_data:
        faculty_data = []
        for sub in subjects:
            faculty_data.append({
                "mnemonic": "",
                "code": "",
                "subject": sub,
                "faculty": ""
            })

    return templates.TemplateResponse(
        "create.html",
        {
            "request": request,
            "years": years,
            "sections": sections,
            "days": days,
            "periods": periods,
            "timetable": timetable,
            "subjects": subjects,
            "faculty_data": faculty_data,
            "faculty_list": faculty_per_class.get(year, []),
            "year_subjects": year_subjects,
            "selected_year": year,
            "selected_section": section
        }
    )
# -------------------------
# Save Timetable
# -------------------------
@app.post("/save")
async def save(request: Request):

    config = get_config()

    days = config["days"]
    periods = config["periods"]

    form = await request.form()

    year = form.get("year")
    section = form.get("section")

    timetable = load_timetable(year, section)

    for day in days:

        new_day = []

        for i, p in enumerate(periods):

            key = f"{day}_{p}"
            value = form.get(key)

            if not value:
                value = timetable.get(day, [""] * len(periods))[i] if day in timetable else ""

            new_day.append(value)

        timetable[day] = new_day

    save_timetable(year, section, timetable)

    return RedirectResponse(f"/view?year={year}&section={section}", status_code=303)

# -------------------------
# Save Faculty
# -------------------------
@app.post("/save-faculty")
async def save_faculty_details(request: Request):

    config = get_config()
    year_subjects = config["year_subjects"]

    form = await request.form()

    year = form.get("year")
    section = form.get("section")

    subjects = year_subjects.get(year, [])

    faculty_data = []

    for i, sub in enumerate(subjects, start=1):

        mnemonic = form.get(f"mnemonic_{i}")
        code = form.get(f"code_{i}")
        faculty = form.get(f"faculty_{i}")

        faculty_data.append({
            "mnemonic": mnemonic,
            "code": code,
            "subject": sub,
            "faculty": faculty
        })

    save_faculty(year, section, faculty_data)

    return RedirectResponse(f"/view?year={year}&section={section}", status_code=303)
# -------------------------
# View Page
# -------------------------
@app.get("/view", response_class=HTMLResponse)
async def view_page(request: Request, year: str = "1st", section: str = "A"):

    config = get_config()

    days = config["days"]
    periods = config["periods"]
    years = config["years"]
    sections = config["sections"]

    timetable = load_timetable(year, section)
    faculty_data = load_faculty(year, section)

    display_table = {}

    for day in days:
        display_table[day] = timetable.get(day, [""] * len(periods))

    return templates.TemplateResponse(
        "view.html",
        {
            "request": request,
            "timetable": display_table,
            "faculty_data": faculty_data,
            "days": days,
            "periods": periods,
            "years": years,
            "sections": sections,
            "selected_year": year,
            "selected_section": section
        }
    )