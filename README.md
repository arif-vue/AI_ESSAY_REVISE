# AI Essay Revision System

## Environment Setup

This project uses environment variables to securely manage sensitive configuration data. Follow these steps to set up your environment:

### 1. Environment Variables Setup

1. Copy the `.env.example` file to `.env`:
   ```bash
   cp .env.example .env
   ```

2. Edit the `.env` file with your actual values:
   ```bash
   # Django Configuration
   SECRET_KEY=your-django-secret-key-here
   DEBUG=True
   
   # Email Configuration
   EMAIL_HOST_USER=your-email@gmail.com
   EMAIL_HOST_PASSWORD=your-gmail-app-password
   DEFAULT_FROM_EMAIL=your-email@gmail.com
   
   # OpenAI API Configuration
   OPENAI_API_KEY=your-openai-api-key-here
   
   # AI Configuration
   AI_EVALUATION_ENABLED=True
   AI_EVALUATION_MODEL=gpt-4o-mini
   
   # Allowed Hosts (comma-separated)
   ALLOWED_HOSTS=localhost,127.0.0.1,testserver
   
   # CORS Origins (comma-separated)
   CORS_ALLOWED_ORIGINS=http://localhost:5173,http://127.0.0.1:5173
   ```

### 2. Important Notes

- **Never commit the `.env` file to version control** - it contains sensitive information
- The `.env.example` file shows the required variables without actual values
- All secret keys and API keys are now loaded from environment variables
- The `.gitignore` file is configured to exclude `.env` files

### 3. Required API Keys

#### OpenAI API Key
1. Go to [OpenAI Platform](https://platform.openai.com/api-keys)
2. Create a new API key
3. Add it to your `.env` file as `OPENAI_API_KEY=sk-proj-...`

#### Gmail App Password (for email functionality)
1. Enable 2-factor authentication on your Gmail account
2. Generate an app password for this application
3. Add it to your `.env` file as `EMAIL_HOST_PASSWORD=your-app-password`

### 4. Installation and Running

1. Install dependencies:
   ```bash
   pip install -r requirements.txt
   ```

2. Run migrations:
   ```bash
   python manage.py migrate
   ```

3. Create a superuser (optional):
   ```bash
   python manage.py createsuperuser
   ```

4. Start the development server:
   ```bash
   python manage.py runserver
   ```

### 5. Testing the Configuration

To verify that your environment variables are properly loaded:

```bash
python manage.py check
```

This command should complete without errors if everything is configured correctly.

### 6. Security Best Practices

- Use strong, unique values for `SECRET_KEY`
- Keep your OpenAI API key secure and monitor usage
- Use environment-specific `.env` files for different deployment environments
- Regularly rotate API keys and passwords
- Never share `.env` files or commit them to version control

### 7. Production Deployment

For production deployment:
- Set `DEBUG=False` in your production `.env` file
- Use a production-grade secret key
- Configure appropriate `ALLOWED_HOSTS`
- Use environment variables or a secure secret management system
- Consider using a production database instead of SQLite

## Project Structure

- `ai_essay_revise/` - Main Django project directory
- `authentications/` - User authentication app
- `students/` - Student-related functionality
- `teachers/` - Teacher-related functionality
- `media/` - User uploaded files
- `env/` - Virtual environment (not committed to git)
