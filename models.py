from sqlalchemy import Column, Integer, String, Index, func
from database import Base



class Student(Base):
    __tablename__ = "students"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(100), nullable=False)
    email = Column(String(100), unique=True, nullable=False)
    course = Column(String(100), nullable=False)
    phone = Column(String(15), nullable=True)
    
class Course(Base):
    __tablename__ = "courses"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(100), nullable=False)


Index(
    "uq_courses_name_lower",
    func.lower(Course.name),
    unique=True
)