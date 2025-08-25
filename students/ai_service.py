import os
import json
from openai import OpenAI
from django.conf import settings

# the newest OpenAI model is "gpt-4o" which was released May 13, 2024.
# do not change this unless explicitly requested by the user
OPENAI_API_KEY = getattr(settings, 'OPENAI_API_KEY', os.environ.get("OPENAI_API_KEY", "default_key"))
openai = OpenAI(api_key=OPENAI_API_KEY)

# Get AI evaluation settings from Django settings
AI_EVALUATION_ENABLED = getattr(settings, 'AI_EVALUATION_ENABLED', True)
AI_SCORING = getattr(settings, 'AI_SCORING', {
    'TOTAL_MARKS': 100,
    'GRAMMAR_MARKS': 25,
    'CLARITY_MARKS': 25,
    'ARGUMENTS_MARKS': 30,
    'VOCABULARY_MARKS': 20
})

def get_openai_client():
    """Get OpenAI client instance"""
    try:
        if OPENAI_API_KEY and OPENAI_API_KEY != "default_key":
            return openai
        return None
    except Exception:
        return None

def get_openai_model():
    """Get OpenAI model name"""
    return "gpt-4o"

def evaluate_essay(content, essay_type, suggestion_level='medium', coaching_level='medium'):
    """
    Evaluate an essay using OpenAI's GPT-4o model
    Returns scores and feedback for Grammar, Clarity, Arguments, and Vocabulary
    """
    # Check if AI evaluation is enabled
    if not AI_EVALUATION_ENABLED:
        return {
            'grammar_score': 0,
            'clarity_score': 0,
            'arguments_score': 0,
            'vocabulary_score': 0,
            'grammar_comment': 'AI evaluation is disabled',
            'clarity_comment': 'AI evaluation is disabled',
            'arguments_comment': 'AI evaluation is disabled',
            'vocabulary_comment': 'AI evaluation is disabled',
            'suggestions': 'AI evaluation is currently disabled. Please contact your instructor.',
            'overall_feedback': 'Manual evaluation required'
        }
    
    try:
        # Get scoring configuration from settings
        grammar_max = AI_SCORING.get('GRAMMAR_MARKS', 25)
        clarity_max = AI_SCORING.get('CLARITY_MARKS', 25)
        arguments_max = AI_SCORING.get('ARGUMENTS_MARKS', 30)
        vocabulary_max = AI_SCORING.get('VOCABULARY_MARKS', 20)
        
        # Create a detailed prompt based on the essay type and levels
        prompt = f"""
        You are an expert essay evaluator. Please evaluate the following {essay_type} essay and provide a detailed analysis.
        
        Suggestion Level: {suggestion_level}
        Coaching Level: {coaching_level}
        
        Essay Content:
        {content}
        
        Please provide your evaluation in JSON format with the following structure:
        {{
            "grammar_score": <score out of {grammar_max}>,
            "clarity_score": <score out of {clarity_max}>, 
            "arguments_score": <score out of {arguments_max}>,
            "vocabulary_score": <score out of {vocabulary_max}>,
            "grammar_comment": "<detailed comment about grammar>",
            "clarity_comment": "<detailed comment about clarity>",
            "arguments_comment": "<detailed comment about arguments>",
            "vocabulary_comment": "<detailed comment about vocabulary>",
            "suggestions": [
                "<specific suggestion 1>",
                "<specific suggestion 2>",
                "<specific suggestion 3>"
            ],
            "overall_feedback": "<general feedback about the essay>",
            "strengths": [
                "<strength 1>",
                "<strength 2>"
            ],
            "areas_for_improvement": [
                "<improvement area 1>",
                "<improvement area 2>"
            ]
        }}
        
        Scoring Guidelines:
        - Grammar ({grammar_max} points): Sentence structure, punctuation, spelling
        - Clarity ({clarity_max} points): Organization, flow, coherence
        - Arguments ({arguments_max} points): Logic, evidence, persuasiveness
        - Vocabulary ({vocabulary_max} points): Word choice, variety, appropriateness
        
        Adjust your feedback intensity based on the coaching level:
        - Light: Basic feedback with simple suggestions
        - Medium: Balanced feedback with moderate detail
        - Intensive: Detailed feedback with comprehensive suggestions
        
        For suggestion level:
        - Low: Conservative, encouraging suggestions
        - Medium: Balanced suggestions for improvement
        - High: Direct, specific suggestions for significant improvement
        """

        response = openai.chat.completions.create(
            model="gpt-4o",
            messages=[
                {
                    "role": "system",
                    "content": "You are an expert essay evaluator with years of experience in academic writing assessment. Provide constructive, detailed feedback that helps students improve their writing skills."
                },
                {
                    "role": "user",
                    "content": prompt
                }
            ],
            response_format={"type": "json_object"},
            max_tokens=2500,
            temperature=0.3
        )

        result = json.loads(response.choices[0].message.content)
        
        # Ensure scores are within valid ranges using dynamic settings
        result['grammar_score'] = max(0, min(grammar_max, result.get('grammar_score', 0)))
        result['clarity_score'] = max(0, min(clarity_max, result.get('clarity_score', 0)))
        result['arguments_score'] = max(0, min(arguments_max, result.get('arguments_score', 0)))
        result['vocabulary_score'] = max(0, min(vocabulary_max, result.get('vocabulary_score', 0)))
        
        # Calculate total score
        total_score = (
            result['grammar_score'] + 
            result['clarity_score'] + 
            result['arguments_score'] + 
            result['vocabulary_score']
        )
        result['total_score'] = total_score
        
        # Convert lists to strings for database storage if needed
        if isinstance(result.get('suggestions'), list):
            result['suggestions'] = '\n'.join(result['suggestions'])
        if isinstance(result.get('strengths'), list):
            result['strengths'] = '\n'.join(result['strengths'])
        if isinstance(result.get('areas_for_improvement'), list):
            result['areas_for_improvement'] = '\n'.join(result['areas_for_improvement'])
        
        return result

    except Exception as e:
        # Return default scores and error message if AI evaluation fails
        return {
            'grammar_score': 0,
            'clarity_score': 0,
            'arguments_score': 0,
            'vocabulary_score': 0,
            'total_score': 0,
            'grammar_comment': 'AI evaluation unavailable',
            'clarity_comment': 'AI evaluation unavailable',
            'arguments_comment': 'AI evaluation unavailable',
            'vocabulary_comment': 'AI evaluation unavailable',
            'suggestions': f'AI evaluation failed: {str(e)}',
            'overall_feedback': 'Please try again later or contact support',
            'strengths': 'Unable to determine strengths at this time',
            'areas_for_improvement': 'Unable to provide improvement suggestions at this time'
        }

def auto_evaluate_essay(essay_instance):
    """
    Automatically evaluate an essay when it's uploaded
    This function is called from the views when a new essay is created
    """
    if not AI_EVALUATION_ENABLED:
        return None
    
    try:
        # Get essay content (prioritizes file upload over text content)
        essay_content = essay_instance.essay_text
        if not essay_content or len(essay_content.strip()) == 0:
            print(f"No content available for essay {essay_instance.id}")
            return None
        
        # Auto-detect essay type if not provided
        essay_type = getattr(essay_instance, 'essay_type', None)
        if not essay_type or essay_type == 'unknown':
            essay_type = detect_essay_type(essay_content)
            essay_instance.essay_type = essay_type
            essay_instance.save()
        
        # Use default levels for automatic evaluation
        evaluation_result = evaluate_essay(
            content=essay_content,
            essay_type=essay_type,
            suggestion_level='medium',
            coaching_level='medium'
        )
        
        # Create or update AI evaluation record
        from .models import Evaluation
        evaluation, created = Evaluation.objects.get_or_create(
            essay=essay_instance,
            evaluated_by=None,  # AI evaluation has no teacher
            defaults={
                'grammar_score': evaluation_result['grammar_score'],
                'clarity_score': evaluation_result['clarity_score'],
                'arguments_score': evaluation_result['arguments_score'],
                'vocabulary_score': evaluation_result['vocabulary_score'],
                'grammar_comment': evaluation_result['grammar_comment'],
                'clarity_comment': evaluation_result['clarity_comment'],
                'arguments_comment': evaluation_result['arguments_comment'],
                'vocabulary_comment': evaluation_result['vocabulary_comment'],
                'suggestions': evaluation_result['suggestions'],
                'overall_feedback': evaluation_result['overall_feedback'],
                'is_ai_evaluation': True
            }
        )
        
        if not created:
            # Update existing AI evaluation
            evaluation.grammar_score = evaluation_result['grammar_score']
            evaluation.clarity_score = evaluation_result['clarity_score']
            evaluation.arguments_score = evaluation_result['arguments_score']
            evaluation.vocabulary_score = evaluation_result['vocabulary_score']
            evaluation.grammar_comment = evaluation_result['grammar_comment']
            evaluation.clarity_comment = evaluation_result['clarity_comment']
            evaluation.arguments_comment = evaluation_result['arguments_comment']
            evaluation.vocabulary_comment = evaluation_result['vocabulary_comment']
            evaluation.suggestions = evaluation_result['suggestions']
            evaluation.overall_feedback = evaluation_result['overall_feedback']
            evaluation.save()
        
        return evaluation
        
    except Exception as e:
        # Log the error but don't fail the essay upload
        print(f"Auto evaluation failed for essay {essay_instance.id}: {str(e)}")
        return None

def auto_evaluate_assignment(assignment_submission):
    """
    Automatically evaluate an assignment submission
    This function is called from the views when a new assignment submission is created
    """
    if not AI_EVALUATION_ENABLED:
        return None
    
    try:
        # For assignments, treat as expository essays by default
        evaluation_result = evaluate_essay(
            content=assignment_submission.submission_text,
            essay_type='expository',
            suggestion_level='medium',
            coaching_level='medium'
        )
        
        # Update assignment submission with AI evaluation
        assignment_submission.ai_grammar_score = evaluation_result['grammar_score']
        assignment_submission.ai_clarity_score = evaluation_result['clarity_score']
        assignment_submission.ai_arguments_score = evaluation_result['arguments_score']
        assignment_submission.ai_vocabulary_score = evaluation_result['vocabulary_score']
        assignment_submission.ai_total_score = (
            evaluation_result['grammar_score'] + 
            evaluation_result['clarity_score'] + 
            evaluation_result['arguments_score'] + 
            evaluation_result['vocabulary_score']
        )
        assignment_submission.ai_feedback = evaluation_result['overall_feedback']
        assignment_submission.ai_suggestions = evaluation_result['suggestions']
        assignment_submission.is_ai_evaluated = True
        assignment_submission.save()
        
        return assignment_submission
        
    except Exception as e:
        # Log the error but don't fail the assignment submission
        print(f"Auto evaluation failed for assignment submission {assignment_submission.id}: {str(e)}")
        return None

    except Exception as e:
        # Return default scores and error message if AI evaluation fails
        return {
            'grammar_score': 0,
            'clarity_score': 0,
            'arguments_score': 0,
            'vocabulary_score': 0,
            'grammar_comment': 'AI evaluation unavailable',
            'clarity_comment': 'AI evaluation unavailable',
            'arguments_comment': 'AI evaluation unavailable',
            'vocabulary_comment': 'AI evaluation unavailable',
            'suggestions': f'AI evaluation failed: {str(e)}',
            'overall_feedback': 'Please try again later or contact support'
        }

def detect_essay_type(content):
    """
    Automatically detect the essay type from the content using AI
    Returns the most likely essay type from the predefined choices
    """
    try:
        prompt = f"""
        Analyze the following essay content and determine its type. Choose from these categories:
        - argumentative: Essays that present an argument with evidence and reasoning
        - narrative: Essays that tell a story or recount experiences
        - literary_analysis: Essays that analyze literature, poems, or other texts
        - expository: Essays that explain, inform, or describe a topic
        - descriptive: Essays that provide detailed descriptions of people, places, or things
        - compare_contrast: Essays that compare and contrast different subjects
        
        Essay Content:
        {content}
        
        Please respond with only the category name (one word) that best matches this essay type.
        """

        response = openai.chat.completions.create(
            model="gpt-4o",
            messages=[
                {
                    "role": "system", 
                    "content": "You are an expert essay classifier. Analyze the content and determine the most appropriate essay type category."
                },
                {
                    "role": "user",
                    "content": prompt
                }
            ],
            max_tokens=10,
            temperature=0.1
        )

        detected_type = response.choices[0].message.content.strip().lower()
        
        # Validate the detected type against our choices
        valid_types = ['argumentative', 'narrative', 'literary_analysis', 'expository', 'descriptive', 'compare_contrast']
        
        if detected_type in valid_types:
            return detected_type
        else:
            # Default to expository if detection fails
            return 'expository'
            
    except Exception as e:
        # Default to expository if AI detection fails
        return 'expository'

def generate_inline_suggestions(content, essay_type='expository', suggestion_level='medium'):
    """
    Generate Grammarly-like inline suggestions with red (remove) and green (add/replace) text highlighting
    Returns structured suggestions that can be accepted or rejected by students
    """
    if not AI_EVALUATION_ENABLED:
        return {
            'suggestions': [],
            'total_suggestions': 0,
            'error': 'AI evaluation is disabled'
        }
    
    try:
        prompt = f"""
        Analyze the following {essay_type} essay and provide Grammarly-like inline suggestions for improvement.
        
        Content to analyze:
        {content}
        
        Please provide suggestions in JSON format with this exact structure:
        {{
            "suggestions": [
                {{
                    "id": "unique_id_1",
                    "type": "grammar|spelling|clarity|style|word_choice|punctuation",
                    "original_text": "exact text to be changed",
                    "suggested_text": "improved replacement text",
                    "start_position": start_character_position,
                    "end_position": end_character_position,
                    "explanation": "clear explanation of why this change is suggested",
                    "confidence": "high|medium|low",
                    "category": "grammar|style|clarity|conciseness|word_choice|punctuation",
                    "action_type": "replace|remove|add",
                    "context": "surrounding text for context (20 chars before and after)"
                }}
            ],
            "total_suggestions": number_of_suggestions,
            "overall_quality_score": score_out_of_100
        }}
        
        Guidelines:
        1. Focus on practical improvements that enhance readability and clarity
        2. Provide specific, actionable suggestions with exact text positions
        3. Include various types: grammar, style, word choice, clarity improvements
        4. Set confidence levels based on how certain you are about the suggestion
        5. For suggestion_level '{suggestion_level}':
           - low: Only critical grammar/spelling errors
           - medium: Grammar, basic style, and clarity improvements
           - high: Comprehensive suggestions including advanced style and word choice
        6. Limit to maximum 20 suggestions to avoid overwhelming the user
        7. Ensure start_position and end_position are accurate character indices
        """

        response = openai.chat.completions.create(
            model="gpt-4o",
            messages=[
                {
                    "role": "system",
                    "content": "You are an expert writing assistant like Grammarly. Analyze text and provide precise, helpful inline suggestions with exact character positions. Be accurate with text positions and provide clear, actionable improvements."
                },
                {
                    "role": "user",
                    "content": prompt
                }
            ],
            response_format={"type": "json_object"},
            max_tokens=3000,
            temperature=0.2
        )

        result = json.loads(response.choices[0].message.content)
        
        # Validate and clean the suggestions
        cleaned_suggestions = []
        for i, suggestion in enumerate(result.get('suggestions', [])):
            # Ensure required fields exist
            if all(key in suggestion for key in ['original_text', 'suggested_text', 'explanation']):
                # Generate a proper unique ID
                import hashlib
                suggestion_text = f"{suggestion['original_text']}_{suggestion['suggested_text']}_{i}"
                unique_id = hashlib.md5(suggestion_text.encode()).hexdigest()[:12]
                suggestion['id'] = suggestion.get('id', f'suggestion_{unique_id}')
                
                suggestion['type'] = suggestion.get('type', 'style')
                suggestion['confidence'] = suggestion.get('confidence', 'medium')
                suggestion['category'] = suggestion.get('category', 'style')
                suggestion['action_type'] = suggestion.get('action_type', 'replace')
                
                # Validate and fix positions more accurately
                original_text = suggestion['original_text']
                start_pos = suggestion.get('start_position', 0)
                end_pos = suggestion.get('end_position', 0)
                
                # Try to find the exact position if not provided or invalid
                if not isinstance(start_pos, int) or not isinstance(end_pos, int) or start_pos >= end_pos:
                    # Search for the original text in the content
                    found_index = content.find(original_text)
                    if found_index != -1:
                        suggestion['start_position'] = found_index
                        suggestion['end_position'] = found_index + len(original_text)
                    else:
                        # Try case-insensitive search
                        lower_content = content.lower()
                        lower_original = original_text.lower()
                        found_index = lower_content.find(lower_original)
                        if found_index != -1:
                            suggestion['start_position'] = found_index
                            suggestion['end_position'] = found_index + len(original_text)
                        else:
                            # Skip this suggestion if we can't find the text
                            print(f"Warning: Could not locate text '{original_text}' in content")
                            continue
                else:
                    # Validate existing positions
                    if start_pos < 0 or end_pos > len(content):
                        print(f"Warning: Invalid positions for suggestion '{original_text}'")
                        continue
                    
                    # Verify the text at these positions matches
                    actual_text = content[start_pos:end_pos]
                    if actual_text != original_text:
                        # Try to find correct position
                        found_index = content.find(original_text)
                        if found_index != -1:
                            suggestion['start_position'] = found_index
                            suggestion['end_position'] = found_index + len(original_text)
                        else:
                            print(f"Warning: Text mismatch for suggestion '{original_text}' at position {start_pos}-{end_pos}")
                            continue
                
                # Add context if not provided
                if 'context' not in suggestion:
                    start = max(0, suggestion['start_position'] - 20)
                    end = min(len(content), suggestion['end_position'] + 20)
                    suggestion['context'] = content[start:end]
                
                cleaned_suggestions.append(suggestion)
        
        return {
            'suggestions': cleaned_suggestions,
            'total_suggestions': len(cleaned_suggestions),
            'overall_quality_score': result.get('overall_quality_score', 75),
            'content_length': len(content)
        }

    except Exception as e:
        return {
            'suggestions': [],
            'total_suggestions': 0,
            'error': f'Failed to generate inline suggestions: {str(e)}',
            'content_length': len(content) if content else 0
        }

def compare_essays(essay1_content, essay2_content, essay1_title="Essay 1", essay2_title="Essay 2"):
    """
    Compare two essays and provide summary and key points
    """
    try:
        prompt = f"""
        Compare the following two essays and provide a detailed analysis.
        
        {essay1_title}:
        {essay1_content}
        
        {essay2_title}:
        {essay2_content}
        
        Please provide your comparison in JSON format with the following structure:
        {{
            "summary": "<overall comparison summary>",
            "key_points": [
                "<key difference/similarity 1>",
                "<key difference/similarity 2>",
                "<key difference/similarity 3>",
                "<key difference/similarity 4>",
                "<key difference/similarity 5>"
            ],
            "strengths_essay1": [
                "<strength 1>",
                "<strength 2>"
            ],
            "strengths_essay2": [
                "<strength 1>",
                "<strength 2>"
            ],
            "recommendations": "<recommendations for improvement>"
        }}
        
        Focus on:
        - Writing style and structure
        - Argument strength and clarity
        - Use of evidence and examples
        - Vocabulary and grammar
        - Overall effectiveness
        """

        response = openai.chat.completions.create(
            model="gpt-4o",
            messages=[
                {
                    "role": "system",
                    "content": "You are an expert writing analyst who specializes in comparing and contrasting written works. Provide detailed, constructive analysis."
                },
                {
                    "role": "user",
                    "content": prompt
                }
            ],
            response_format={"type": "json_object"},
            max_tokens=1500,
            temperature=0.3
        )

        result = json.loads(response.choices[0].message.content)
        return result

    except Exception as e:
        return {
            'summary': f'Essay comparison failed: {str(e)}',
            'key_points': ['Comparison unavailable due to technical error'],
            'strengths_essay1': ['Analysis unavailable'],
            'strengths_essay2': ['Analysis unavailable'],
            'recommendations': 'Please try again later or contact support'
        }
