from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from fastapi.staticfiles import StaticFiles
import json
import os
import random

app = FastAPI()

app.mount("/static", StaticFiles(directory="static"), name="static")

templates = Jinja2Templates(directory="templates")

DATA_DIR = "data"

ROW_NUMS = ["I", "II", "III", "IV", "V", "VI"]
PERIODS = ["P1","P2","P3","P4","P5"]

TOTAL_CLASSES = len(ROW_NUMS) * len(PERIODS)

os.makedirs(DATA_DIR, exist_ok=True)

# -----------------------------
# File helpers
# -----------------------------

def get_faculty_file(year, section):
    return f"{DATA_DIR}/faculty-{year}-{section}.json"


def get_timetable_file(year, section):
    return f"{DATA_DIR}/timetable-{year}-{section}.json"


def load_faculty(year, section):

    file = get_faculty_file(year, section)

    if os.path.exists(file):
        with open(file) as f:
            return json.load(f)

    return []
def load_all_faculty_timetables():
    """Return a dict of teacher availability from all timetables"""
    teacher_schedule = {}
    
    for fname in os.listdir(DATA_DIR):
        if fname.startswith("timetable-") and fname.endswith(".json"):
            with open(os.path.join(DATA_DIR, fname)) as f:
                tt = json.load(f)
            
            for day, periods in tt.items():
                for idx, sub in enumerate(periods):
                    if not sub:
                        continue
                    # find teacher for this subject from corresponding faculty file
                    parts = fname.replace(".json","").split("-")  # timetable-1-A
                    year = parts[1]
                    section = parts[2]
                    faculty_file = get_faculty_file(year, section)
                    if os.path.exists(faculty_file):
                        with open(faculty_file) as ff:
                            faculty = json.load(ff)
                        teacher = next((x["teacher"] for x in faculty if x["subject"]==sub), None)
                        if teacher:
                            if teacher not in teacher_schedule:
                                teacher_schedule[teacher] = {d:[False]*len(PERIODS) for d in ROW_NUMS}
                            teacher_schedule[teacher][day][idx] = True
    return teacher_schedule

def save_faculty(year, section, data):

    file = get_faculty_file(year, section)

    with open(file,"w") as f:
        json.dump(data,f,indent=4)


def load_timetable(year, section):

    file = get_timetable_file(year, section)

    if os.path.exists(file):
        with open(file) as f:
            return json.load(f)

    return {d:[""]*len(PERIODS) for d in ROW_NUMS}

@app.post("/copy-faculty")
async def copy_faculty(data: dict):

    year = data["year"]
    from_sec = data["from_section"]
    to_sec = data["to_section"]

    src = get_faculty_file(year, from_sec)
    dst = get_faculty_file(year, to_sec)

    if os.path.exists(src):

        with open(src) as f:
            content = json.load(f)

        with open(dst,"w") as f:
            json.dump(content,f,indent=4)

    return {"status":"success"}
def save_timetable(year, section, data):

    file = get_timetable_file(year, section)

    with open(file,"w") as f:
        json.dump(data,f,indent=4)


# -----------------------------
# Timetable Generator
# -----------------------------
def generate_timetable(subjects):
    timetable = {d: [""] * len(PERIODS) for d in ROW_NUMS}

    teacher_schedule = load_all_faculty_timetables()

    subject_daily_count = {}
    theory_subjects = []
    labs = []
    total_occ = 0
    lab_day_used = {d: False for d in ROW_NUMS}

    # prepare data
    for s in subjects:
        subject = s["subject"]
        teacher = s["teacher"]
        occ = int(s["occurrence"])
        total_occ += occ

        if teacher not in teacher_schedule:
            teacher_schedule[teacher] = {d: [False] * len(PERIODS) for d in ROW_NUMS}

        subject_daily_count[subject] = {d: 0 for d in ROW_NUMS}

        if s["type"] == "lab":
            labs.append({"subject": subject, "teacher": teacher, "occurrence": occ})
        else:
            theory_subjects.append({"subject": subject, "teacher": teacher, "remaining": occ})

    if total_occ != TOTAL_CLASSES:
        raise Exception("Total occurrence must equal 30")

    # place labs - do NOT shuffle ROW_NUMS
    for lab in labs:
        subject, teacher, occ = lab["subject"], lab["teacher"], lab["occurrence"]
        for d in ROW_NUMS:  # stable order
            if lab_day_used[d]:
                continue
            slots = [0,1,2] if occ==3 else [3,4]
            if all(timetable[d][s]=="" and not teacher_schedule[teacher][d][s] for s in slots):
                for s in slots:
                    timetable[d][s] = subject
                    teacher_schedule[teacher][d][s] = True
                    subject_daily_count[subject][d] += 1
                lab_day_used[d] = True
                break

    # place theory subjects - again, stable order
    subjects_remaining = True
    while subjects_remaining:
        subjects_remaining = False
        random.shuffle(theory_subjects)  # optional: shuffle **subjects**, not rows
        for sub in theory_subjects:
            if sub["remaining"] <= 0:
                continue
            subject, teacher = sub["subject"], sub["teacher"]
            placed = False
            for d in ROW_NUMS:  # stable order
                for p in range(len(PERIODS)):
                    if timetable[d][p] != "" or teacher_schedule[teacher][d][p]:
                        continue
                    if subject_daily_count[subject][d] >= 2:
                        continue
                    timetable[d][p] = subject
                    teacher_schedule[teacher][d][p] = True
                    subject_daily_count[subject][d] += 1
                    sub["remaining"] -= 1
                    placed = True
                    subjects_remaining = True
                    break
                if placed:
                    break

    return timetable
# -----------------------------
# Routes
# -----------------------------

@app.get("/",response_class=HTMLResponse)
async def home(request:Request):

    years=[1,2,3]
    sections=["A","B"]

    return templates.TemplateResponse(
        "index.html",
        {
            "request":request,
            "years":years,
            "sections":sections
        }
    )


@app.post("/save-faculty")
async def save_faculty_route(request:Request):

    form = await request.form()

    year = form.get("year")
    section = form.get("section")

    subjects=[]
    i=1

    while True:

        subject=form.get(f"subject_{i}")

        if not subject:
            break

        subjects.append({
            "subject":subject,
            "teacher":form.get(f"teacher_{i}"),
            "type":form.get(f"type_{i}"),
            "occurrence":int(form.get(f"occurrence_{i}") or 0)
        })

        i+=1


    save_faculty(year, section, subjects)

    return RedirectResponse(
        url=f"/create?year={year}&section={section}",
        status_code=303
    )


@app.post("/generate")
async def generate(request:Request):

    form = await request.form()

    year = form.get("year")
    section = form.get("section")

    faculty = load_faculty(year, section)

    timetable = generate_timetable(faculty)

    save_timetable(year, section, timetable)

    return RedirectResponse(
        f"/view?year={year}&section={section}",
        status_code=303
    )


@app.get("/view",response_class=HTMLResponse)
async def view(request:Request, year:int=1, section:str="A"):

    timetable = load_timetable(year, section)

    return templates.TemplateResponse(
    "view.html",
    {
        "request": request,
        "timetable": timetable,
        "row_nums": ROW_NUMS,  # send roman numerals
        "periods": PERIODS,
        "year": year,
        "section": section
    }
)

@app.get("/create", response_class=HTMLResponse)
async def create_page(request: Request, year:int=1, section:str="A"):

    faculty = load_faculty(year, section)
    timetable = load_timetable(year, section)

    return templates.TemplateResponse(
        "create.html",
        {
            "request": request,
            "year": year,
            "section": section,
            "faculty": faculty,
            "timetable": timetable,
            "row_nums": ROW_NUMS,
            "row_order": ROW_NUMS,
            "periods": PERIODS
        }
    )


@app.post("/update-timetable")
async def update_timetable(request: Request):

    form = await request.form()

    year = form.get("year")
    section = form.get("section")

    timetable = {}

    for day in ROW_NUMS:

        timetable[day] = []

        for p in range(1,6):
            val = form.get(f"{day}_{p}")
            timetable[day].append(val)

    save_timetable(year, section, timetable)

    return RedirectResponse(
        url=f"/create?year={year}&section={section}",
        status_code=303
    )