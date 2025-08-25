from django.contrib import admin
from students.admin import (
    EssayAdmin, AssignmentAdmin, AssignmentSubmissionAdmin, 
    EvaluationAdmin, TeacherStudentRelationAdmin
)

# Teachers app uses the same models as students app, so no additional admin registration needed
# All models are already registered in students.admin
