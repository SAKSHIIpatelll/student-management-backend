
from fastapi import FastAPI, Depends, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.orm import Session
from pydantic import BaseModel, ConfigDict, EmailStr, field_validator

from database import engine, SessionLocal, Base
from models import Student, Course
from sqlalchemy import func
from fastapi import Query


# Create database tables
Base.metadata.create_all(bind=engine)


# Create FastAPI application
app = FastAPI()


# Allow React frontend to connect
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173"
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ==========================================
# PYDANTIC SCHEMAS
# ==========================================

# Student schema
class StudentCreate(BaseModel):
    name: str
    email: EmailStr
    course: str
    phone: str | None = None

    @field_validator("name", "course")
    @classmethod
    def validate_required_text(cls, value):
        if not value.strip():
            raise ValueError("This field cannot be empty")
        return value.strip()

    @field_validator("phone")
    @classmethod
    def validate_phone(cls, value):
        if value is None or value == "":
            return None

        import re

        if not re.fullmatch(r"[6-9][0-9]{9}", value):
            raise ValueError(
                "Phone number must be a valid 10-digit Indian mobile number"
            )

        return value


class StudentResponse(StudentCreate):
    id: int

    model_config = ConfigDict(from_attributes=True)


# Course schema
class CourseCreate(BaseModel):
    name: str

    @field_validator("name")
    @classmethod
    def validate_course_name(cls, value):
        if not value.strip():
            raise ValueError("Course name cannot be empty")
        return value.strip()



class CourseResponse(BaseModel):
    id: int | None = None
    name: str
    total_students: int = 0

    model_config = ConfigDict(from_attributes=True)
    
# ==========================================
# DATABASE CONNECTION
# ==========================================

def get_db():
    db = SessionLocal()

    try:
        yield db
    finally:
        db.close()


# ==========================================
# STUDENT CRUD APIs
# ==========================================

# CREATE - Add student
@app.post("/students/", response_model=StudentResponse)
def create_student(
    student: StudentCreate,
    db: Session = Depends(get_db)
):

    existing_student = db.query(Student).filter(
        Student.email == student.email
    ).first()

    if existing_student:
        raise HTTPException(
            status_code=400,
            detail="Email already exists"
        )

    new_student = Student(**student.model_dump())

    db.add(new_student)
    db.commit()
    db.refresh(new_student)

    return new_student


# READ - Get all students
@app.get("/students/", response_model=list[StudentResponse])
def get_students(db: Session = Depends(get_db)):

    students = db.query(Student).all()

    return students


# READ - Get student by ID
@app.get("/students/{student_id}", response_model=StudentResponse)
def get_student(
    student_id: int,
    db: Session = Depends(get_db)
):

    student = db.query(Student).filter(
        Student.id == student_id
    ).first()

    if not student:
        raise HTTPException(
            status_code=404,
            detail="Student not found"
        )

    return student


# UPDATE - Update student
@app.put("/students/{student_id}", response_model=StudentResponse)
def update_student(
    student_id: int,
    updated_data: StudentCreate,
    db: Session = Depends(get_db)
):

    student = db.query(Student).filter(
        Student.id == student_id
    ).first()

    if not student:
        raise HTTPException(
            status_code=404,
            detail="Student not found"
        )

    duplicate_email = db.query(Student).filter(
        Student.email == updated_data.email,
        Student.id != student_id
    ).first()

    if duplicate_email:
        raise HTTPException(
            status_code=400,
            detail="Email already exists"
        )

    student.name = updated_data.name
    student.email = updated_data.email
    student.course = updated_data.course
    student.phone = updated_data.phone

    db.commit()
    db.refresh(student)

    return student


# DELETE - Delete student
@app.delete("/students/{student_id}")
def delete_student(
    student_id: int,
    db: Session = Depends(get_db)
):

    student = db.query(Student).filter(
        Student.id == student_id
    ).first()

    if not student:
        raise HTTPException(
            status_code=404,
            detail="Student not found"
        )

    db.delete(student)
    db.commit()

    return {"message": "Student deleted successfully"}


# ==========================================
# COURSE APIs
# ==========================================

# CREATE - Add course
@app.post("/courses/", response_model=CourseResponse)
def create_course(
    course: CourseCreate,
    db: Session = Depends(get_db)
):
    course_name = course.name.strip()

    # Convert name to lowercase for duplicate checking
    normalized_name = course_name.lower()

    existing_course = db.query(Course).filter(
        func.lower(Course.name) == normalized_name
    ).first()

    if existing_course:
        raise HTTPException(
            status_code=400,
            detail="Course already exists"
        )

    new_course = Course(name=course_name)

    db.add(new_course)
    db.commit()
    db.refresh(new_course)

    return new_course



# READ - Get all courses from both tables
@app.get("/courses/", response_model=list[CourseResponse])
def get_courses(db: Session = Depends(get_db)):

    result = []
    existing_names = set()

    # 1. Get courses from Course table
    courses = db.query(Course).order_by(Course.id.desc()).all()

    for course in courses:

        normalized_name = course.name.strip().lower()

        total_students = db.query(Student).filter(
            func.lower(func.trim(Student.course)) == normalized_name
        ).count()

        result.append({
            "id": course.id,
            "name": course.name,
            "total_students": total_students
        })

        existing_names.add(normalized_name)

    # 2. Get course names from Student table
    student_courses = db.query(
        Student.course
    ).distinct().all()

    for row in student_courses:

        course_name = row[0].strip()

        if not course_name:
            continue

        normalized_name = course_name.lower()

        # Avoid duplicate course names
        if normalized_name not in existing_names:

            total_students = db.query(Student).filter(
                func.lower(func.trim(Student.course)) == normalized_name
            ).count()

            result.append({
                "id": None,
                "name": course_name,
                "total_students": total_students
            })

            existing_names.add(normalized_name)

    return result



# SEARCH - Search courses from both tables
@app.get("/courses/search/", response_model=list[CourseResponse])
def search_courses(
    q: str = Query(..., min_length=1),
    db: Session = Depends(get_db)
):
    search_term = q.strip()

    if not search_term:
        raise HTTPException(
            status_code=400,
            detail="Search term cannot be empty"
        )

    result = []
    existing_names = set()

    # 1. Search in Course table
    courses = db.query(Course).filter(
        Course.name.ilike(f"%{search_term}%")
    ).order_by(Course.name.asc()).all()

    for course in courses:

        normalized_name = course.name.strip().lower()

        total_students = db.query(Student).filter(
            func.lower(func.trim(Student.course)) == normalized_name
        ).count()

        result.append({
            "id": course.id,
            "name": course.name,
            "total_students": total_students
        })

        existing_names.add(normalized_name)

    # 2. Search course names from Student table
    student_courses = db.query(
        Student.course
    ).filter(
        Student.course.ilike(f"%{search_term}%")
    ).distinct().all()

    for row in student_courses:

        course_name = row[0].strip()

        if not course_name:
            continue

        normalized_name = course_name.lower()

        if normalized_name not in existing_names:

            total_students = db.query(Student).filter(
                func.lower(func.trim(Student.course)) == normalized_name
            ).count()

            result.append({
                "id": None,
                "name": course_name,
                "total_students": total_students
            })

            existing_names.add(normalized_name)

    return result


# DELETE - Delete course safely
@app.delete("/courses/{course_id}")
def delete_course(
    course_id: int,
    db: Session = Depends(get_db)
):

    course = db.query(Course).filter(
        Course.id == course_id
    ).first()

    if not course:
        raise HTTPException(
            status_code=404,
            detail="Course not found"
        )

    # Check how many students are enrolled
    enrolled_students = db.query(Student).filter(
        Student.course.ilike(course.name)
    ).count()

    # Prevent deletion if students are enrolled
    if enrolled_students > 0:
        raise HTTPException(
            status_code=400,
            detail=(
                "This course is assigned to students. "
                "Update those student records before removing it."
            )
        )

    db.delete(course)
    db.commit()

    return {
        "message": "Course deleted successfully"
    }
