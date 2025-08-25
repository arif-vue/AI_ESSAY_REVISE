from django.db import models
from django.conf import settings
from django.utils import timezone
import os

# File processing imports
try:
    import pypdf
    from docx import Document
except ImportError:
    pypdf = None
    Document = None

class Essay(models.Model):
    ESSAY_TYPES = (
        ('argumentative', 'Argumentative Essay'),
        ('narrative', 'Narrative Essay'),
        ('literary_analysis', 'Literary Analysis'),
        ('expository', 'Expository Essay'),
        ('descriptive', 'Descriptive Essay'),
        ('compare_contrast', 'Compare/Contrast Essay'),
    )
    
    SUGGESTION_LEVELS = (
        ('Low - Conservative suggestions', 'Low - Conservative suggestions'),
        ('Medium - Balanced suggestions', 'Medium - Balanced suggestions'),
        ('High - Aggressive suggestions', 'High - Aggressive suggestions'),
    )
    
    COACHING_LEVELS = (
        ('Light - Basic feedback', 'Light - Basic feedback'),
        ('Medium - Balanced feedback', 'Medium - Balanced feedback'),
        ('Intensive - Detailed feedback', 'Intensive - Detailed feedback'),
    )
    
    STATUS_CHOICES = (
        ('pending', 'Pending'),
        ('reviewed', 'Reviewed'),
    )

    student = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='essays')
    title = models.CharField(max_length=200)
    essay_type = models.CharField(max_length=20, choices=ESSAY_TYPES, blank=True, null=True, help_text="Auto-detected by AI")
    content = models.TextField(blank=True, null=True, help_text="For legacy support - new essays use file_upload only")
    file_upload = models.FileField(upload_to='essays/', blank=True, null=True, help_text="Essay file upload (PDF, DOCX, TXT)")
    suggestion_level = models.CharField(max_length=50, choices=SUGGESTION_LEVELS, default='Medium - Balanced suggestions')
    coaching_level = models.CharField(max_length=50, choices=COACHING_LEVELS, default='Medium - Balanced feedback')
    status = models.CharField(max_length=10, choices=STATUS_CHOICES, default='pending')
    
    # New fields for inline suggestions feature
    updated_text = models.TextField(blank=True, null=True, help_text="Essay text after accepting/rejecting suggestions")
    suggestions = models.JSONField(default=list, blank=True, help_text="Inline suggestions for improvement")
    
    submitted_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def save(self, *args, **kwargs):
        # Initialize updated_text with original content if empty
        if not self.updated_text:
            self.updated_text = self.essay_text
        super().save(*args, **kwargs)
    
    @property
    def current_text(self):
        """Get the current text (updated if available, otherwise original)"""
        return self.updated_text or self.essay_text
    
    def apply_suggestion(self, suggestion_id, suggestions_list):
        """Apply a specific suggestion to the updated_text"""
        suggestion = None
        for sug in suggestions_list:
            if sug.get('id') == suggestion_id:
                suggestion = sug
                break
        
        if not suggestion:
            return False, "Suggestion not found"
        
        try:
            current_text = self.updated_text or self.essay_text
            start_pos = suggestion['start_position']
            end_pos = suggestion['end_position']
            original_text = suggestion['original_text']
            suggested_text = suggestion['suggested_text']
            
            # Validate position
            if start_pos < 0 or end_pos > len(current_text):
                return False, "Invalid position range"
            
            # Verify text matches
            actual_text = current_text[start_pos:end_pos]
            if actual_text != original_text:
                return False, f"Text mismatch: expected '{original_text}', found '{actual_text}'"
            
            # Apply the change
            new_text = current_text[:start_pos] + suggested_text + current_text[end_pos:]
            self.updated_text = new_text
            
            # Remove the applied suggestion and adjust positions of remaining suggestions
            remaining_suggestions = []
            position_shift = len(suggested_text) - len(original_text)
            
            for sug in suggestions_list:
                if sug['id'] != suggestion_id:
                    # Adjust positions if this suggestion comes after the applied one
                    if sug['start_position'] > end_pos:
                        sug['start_position'] += position_shift
                        sug['end_position'] += position_shift
                    remaining_suggestions.append(sug)
            
            self.suggestions = remaining_suggestions
            self.save()
            
            return True, "Suggestion applied successfully"
            
        except Exception as e:
            return False, f"Error applying suggestion: {str(e)}"
    
    def remove_suggestion(self, suggestion_id):
        """Remove a suggestion without applying it"""
        original_count = len(self.suggestions)
        updated_suggestions = [s for s in self.suggestions if s.get('id') != suggestion_id]
        self.suggestions = updated_suggestions
        self.save()
        return len(updated_suggestions) < original_count

    @property
    def essay_text(self):
        """Return content for display - prioritize file upload over text content (original essay for teachers)"""
        if self.file_upload:
            return self._extract_text_from_file()
        elif self.content:
            return self.content
        return ""
    
    @property
    def student_essay_text(self):
        """Return updated text for students, fallback to original if no updates"""
        if self.updated_text:
            return self.updated_text
        return self.essay_text
    
    def _extract_text_from_file(self):
        """Extract text content from uploaded file"""
        if not self.file_upload:
            return ""
        
        try:
            file_path = self.file_upload.path
            file_extension = os.path.splitext(self.file_upload.name)[1].lower()
            
            if file_extension == '.pdf':
                return self._extract_from_pdf(file_path)
            elif file_extension in ['.docx', '.doc']:
                return self._extract_from_docx(file_path)
            elif file_extension == '.txt':
                return self._extract_from_txt(file_path)
            else:
                return f"Unsupported file type: {file_extension}. Please upload PDF, DOCX, or TXT files."
                
        except Exception as e:
            return f"Error reading file: {str(e)}. Please check your file and try again."
    
    def _extract_from_pdf(self, file_path):
        """Extract text from PDF file"""
        if not pypdf:
            return f"PDF processing not available. File uploaded: {self.file_upload.name}"
        
        try:
            text = ""
            with open(file_path, 'rb') as file:
                pdf_reader = pypdf.PdfReader(file)
                for page in pdf_reader.pages:
                    text += page.extract_text() + "\n"
            
            if text.strip():
                return text.strip()
            else:
                return f"Could not extract text from PDF. File may be image-based or corrupted: {self.file_upload.name}"
                
        except Exception as e:
            return f"Error reading PDF file {self.file_upload.name}: {str(e)}"
    
    def _extract_from_docx(self, file_path):
        """Extract text from DOCX file"""
        if not Document:
            return f"DOCX processing not available. File uploaded: {self.file_upload.name}"
        
        try:
            doc = Document(file_path)
            text = ""
            for paragraph in doc.paragraphs:
                text += paragraph.text + "\n"
            
            if text.strip():
                return text.strip()
            else:
                return f"No text content found in DOCX file: {self.file_upload.name}"
                
        except Exception as e:
            return f"Error reading DOCX file {self.file_upload.name}: {str(e)}"
    
    def _extract_from_txt(self, file_path):
        """Extract text from TXT file"""
        try:
            with open(file_path, 'r', encoding='utf-8') as file:
                text = file.read()
            
            if text.strip():
                return text.strip()
            else:
                return f"No text content found in TXT file: {self.file_upload.name}"
                
        except UnicodeDecodeError:
            # Try with different encoding
            try:
                with open(file_path, 'r', encoding='latin-1') as file:
                    text = file.read()
                return text.strip() if text.strip() else f"No text content found in TXT file: {self.file_upload.name}"
            except Exception as e:
                return f"Error reading TXT file {self.file_upload.name}: {str(e)}"
        except Exception as e:
            return f"Error reading TXT file {self.file_upload.name}: {str(e)}"

    def __str__(self):
        return f"{self.title} by {self.student.email}"

    class Meta:
        ordering = ['-submitted_at']

class Assignment(models.Model):
    ESSAY_TYPES = (
        ('argumentative', 'Argumentative Essay'),
        ('narrative', 'Narrative Essay'),
        ('literary_analysis', 'Literary Analysis'),
        ('expository', 'Expository Essay'),
        ('descriptive', 'Descriptive Essay'),
        ('compare_contrast', 'Compare/Contrast Essay'),
    )
    
    teacher = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='created_assignments')
    title = models.CharField(max_length=200)
    essay_type = models.CharField(max_length=20, choices=ESSAY_TYPES, blank=True, null=True, help_text="Will be auto-detected from submissions")
    description = models.TextField(blank=True)
    due_date = models.DateTimeField()
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"{self.title} by {self.teacher.email}"

    class Meta:
        ordering = ['-created_at']

class AssignmentSubmission(models.Model):
    ESSAY_TYPES = (
        ('argumentative', 'Argumentative Essay'),
        ('narrative', 'Narrative Essay'),
        ('literary_analysis', 'Literary Analysis'),
        ('expository', 'Expository Essay'),
        ('descriptive', 'Descriptive Essay'),
        ('compare_contrast', 'Compare/Contrast Essay'),
    )
    
    SUGGESTION_LEVELS = (
        ('Low - Conservative suggestions', 'Low - Conservative suggestions'),
        ('Medium - Balanced suggestions', 'Medium - Balanced suggestions'),
        ('High - Aggressive suggestions', 'High - Aggressive suggestions'),
    )
    
    COACHING_LEVELS = (
        ('Light - Basic feedback', 'Light - Basic feedback'),
        ('Medium - Balanced feedback', 'Medium - Balanced feedback'),
        ('Intensive - Detailed feedback', 'Intensive - Detailed feedback'),
    )
    
    STATUS_CHOICES = (
        ('pending', 'Pending'),
        ('reviewed', 'Reviewed'),
    )

    assignment = models.ForeignKey(Assignment, on_delete=models.CASCADE, related_name='submissions')
    student = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='submissions')
    content = models.TextField(blank=True, null=True, help_text="Essay text content")
    file_upload = models.FileField(upload_to='assignments/', blank=True, null=True, help_text="Essay file upload (PDF, DOCX)")
    detected_essay_type = models.CharField(max_length=20, choices=ESSAY_TYPES, blank=True, null=True, help_text="Auto-detected essay type")
    suggestion_level = models.CharField(max_length=50, choices=SUGGESTION_LEVELS, default='Medium - Balanced suggestions')
    coaching_level = models.CharField(max_length=50, choices=COACHING_LEVELS, default='Medium - Balanced feedback')
    status = models.CharField(max_length=10, choices=STATUS_CHOICES, default='pending')
    submitted_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    # AI Evaluation Fields
    ai_grammar_score = models.IntegerField(default=0, help_text="AI Grammar score out of 25")
    ai_clarity_score = models.IntegerField(default=0, help_text="AI Clarity score out of 25")
    ai_arguments_score = models.IntegerField(default=0, help_text="AI Arguments score out of 30")
    ai_vocabulary_score = models.IntegerField(default=0, help_text="AI Vocabulary score out of 20")
    ai_total_score = models.IntegerField(default=0, help_text="Total AI score out of 100")
    ai_feedback = models.TextField(blank=True, help_text="AI overall feedback")
    ai_suggestions = models.TextField(blank=True, help_text="AI suggestions for improvement")
    is_ai_evaluated = models.BooleanField(default=False, help_text="True if evaluated by AI")

    @property
    def submission_text(self):
        """Return content for AI evaluation - either text or extracted from file"""
        if self.content:
            return self.content
        elif self.file_upload:
            return self._extract_text_from_file()
        return ""
    
    def _extract_text_from_file(self):
        """Extract text content from uploaded file"""
        if not self.file_upload:
            return ""
        
        try:
            file_path = self.file_upload.path
            file_extension = os.path.splitext(self.file_upload.name)[1].lower()
            
            if file_extension == '.pdf':
                return self._extract_from_pdf(file_path)
            elif file_extension in ['.docx', '.doc']:
                return self._extract_from_docx(file_path)
            elif file_extension == '.txt':
                return self._extract_from_txt(file_path)
            else:
                return f"Unsupported file type: {file_extension}. Please upload PDF, DOCX, or TXT files."
                
        except Exception as e:
            return f"Error reading file: {str(e)}. Please check your file and try again."
    
    def _extract_from_pdf(self, file_path):
        """Extract text from PDF file"""
        if not pypdf:
            return f"PDF processing not available. File uploaded: {self.file_upload.name}"
        
        try:
            text = ""
            with open(file_path, 'rb') as file:
                pdf_reader = pypdf.PdfReader(file)
                for page in pdf_reader.pages:
                    text += page.extract_text() + "\n"
            
            if text.strip():
                return text.strip()
            else:
                return f"Could not extract text from PDF. File may be image-based or corrupted: {self.file_upload.name}"
                
        except Exception as e:
            return f"Error reading PDF file {self.file_upload.name}: {str(e)}"
    
    def _extract_from_docx(self, file_path):
        """Extract text from DOCX file"""
        if not Document:
            return f"DOCX processing not available. File uploaded: {self.file_upload.name}"
        
        try:
            doc = Document(file_path)
            text = ""
            for paragraph in doc.paragraphs:
                text += paragraph.text + "\n"
            
            if text.strip():
                return text.strip()
            else:
                return f"No text content found in DOCX file: {self.file_upload.name}"
                
        except Exception as e:
            return f"Error reading DOCX file {self.file_upload.name}: {str(e)}"
    
    def _extract_from_txt(self, file_path):
        """Extract text from TXT file"""
        try:
            with open(file_path, 'r', encoding='utf-8') as file:
                text = file.read()
            
            if text.strip():
                return text.strip()
            else:
                return f"No text content found in TXT file: {self.file_upload.name}"
                
        except UnicodeDecodeError:
            # Try with different encoding
            try:
                with open(file_path, 'r', encoding='latin-1') as file:
                    text = file.read()
                return text.strip() if text.strip() else f"No text content found in TXT file: {self.file_upload.name}"
            except Exception as e:
                return f"Error reading TXT file {self.file_upload.name}: {str(e)}"
        except Exception as e:
            return f"Error reading TXT file {self.file_upload.name}: {str(e)}"
    
    def clean(self):
        """Validate that either content or file_upload is provided, but not both"""
        from django.core.exceptions import ValidationError
        if self.content and self.file_upload:
            raise ValidationError("Please provide either text content OR file upload, not both.")
        if not self.content and not self.file_upload:
            raise ValidationError("Please provide either text content OR file upload.")

    def __str__(self):
        return f"{self.assignment.title} submission by {self.student.email}"

    class Meta:
        ordering = ['-submitted_at']
        unique_together = ['assignment', 'student']

class Evaluation(models.Model):
    FEEDBACK_CHOICES = (
        ('inadequate', 'Inadequate'),
        ('needs_improvement', 'Needs Improvement'),
        ('satisfactory', 'Satisfactory'),
        ('good', 'Good'),
        ('excellent', 'Excellent'),
    )

    # Generic foreign key to support both Essay and AssignmentSubmission
    # Changed essay from OneToOneField to ForeignKey to allow multiple teacher evaluations
    essay = models.ForeignKey(Essay, on_delete=models.CASCADE, null=True, blank=True, related_name='evaluations')
    assignment_submission = models.OneToOneField(AssignmentSubmission, on_delete=models.CASCADE, null=True, blank=True, related_name='evaluation')
    
    # AI Evaluation Scores (out of 100 total)
    grammar_score = models.IntegerField(default=0, help_text="Score out of 25")
    clarity_score = models.IntegerField(default=0, help_text="Score out of 25")
    arguments_score = models.IntegerField(default=0, help_text="Score out of 30")
    vocabulary_score = models.IntegerField(default=0, help_text="Score out of 20")
    
    # AI Comments for each category
    grammar_comment = models.TextField(blank=True)
    clarity_comment = models.TextField(blank=True)
    arguments_comment = models.TextField(blank=True)
    vocabulary_comment = models.TextField(blank=True)
    
    # AI Suggestions
    suggestions = models.TextField(blank=True, help_text="AI suggestions for improvement")
    overall_feedback = models.TextField(blank=True, help_text="AI overall feedback")
    
    # AI Evaluation Flag
    is_ai_evaluation = models.BooleanField(default=True, help_text="True if evaluated by AI, False if manual")
    evaluated_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='ai_evaluations_given')
    
    # Teacher Evaluation (if reviewed by teacher)
    teacher_grammar_score = models.IntegerField(null=True, blank=True, help_text="Teacher score out of 25")
    teacher_clarity_score = models.IntegerField(null=True, blank=True, help_text="Teacher score out of 25")
    teacher_arguments_score = models.IntegerField(null=True, blank=True, help_text="Teacher score out of 30")
    teacher_vocabulary_score = models.IntegerField(null=True, blank=True, help_text="Teacher score out of 20")
    
    # Teacher Comments
    teacher_grammar_comment = models.TextField(blank=True)
    teacher_clarity_comment = models.TextField(blank=True)
    teacher_arguments_comment = models.TextField(blank=True)
    teacher_vocabulary_comment = models.TextField(blank=True)
    
    # Teacher Overall Feedback
    teacher_feedback = models.CharField(max_length=20, choices=FEEDBACK_CHOICES, blank=True)
    teacher_general_comment = models.TextField(blank=True)
    
    evaluated_by_teacher = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='evaluations_given')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    @property
    def total_ai_score(self):
        return self.grammar_score + self.clarity_score + self.arguments_score + self.vocabulary_score

    @property
    def total_teacher_score(self):
        if all([self.teacher_grammar_score, self.teacher_clarity_score, self.teacher_arguments_score, self.teacher_vocabulary_score]):
            return self.teacher_grammar_score + self.teacher_clarity_score + self.teacher_arguments_score + self.teacher_vocabulary_score
        return None

    def __str__(self):
        if self.essay:
            return f"Evaluation for {self.essay.title}"
        elif self.assignment_submission:
            return f"Evaluation for {self.assignment_submission.assignment.title}"
        return f"Evaluation #{self.id}"

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=['essay', 'evaluated_by'],
                condition=models.Q(essay__isnull=False, evaluated_by__isnull=False),
                name='unique_teacher_essay_evaluation'
            ),
        ]

class TeacherStudentRelation(models.Model):
    STATUS_CHOICES = (
        ('pending', 'Pending'),
        ('accepted', 'Accepted'),
    )

    teacher = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='student_relations')
    student = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='teacher_relations')
    status = models.CharField(max_length=10, choices=STATUS_CHOICES, default='pending')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"{self.teacher.email} -> {self.student.email} ({self.status})"

    class Meta:
        unique_together = ['teacher', 'student']
