# FaithfulMail
FaithfulMail is a web application built with Django that helps users write professional emails in a short time.

## Table of Contents
  1. [Features](#features)
  2. [Tech Stack](#tech-stack)
  3. [Project Structure](#project-structure)
  4. [Demo](#demo)
  5. [Installation](#installation)
  6. [Usage](#usage)
  7. [Contributing](#contributing)
  8. [License](#license)

## Features
- **User Authentication**: Secure login using Auth0, with Google and email-based authentication.
- **AI-Powered Rephrasing**: Transform plain text into professionally worded emails using Gemini.
- **Tone choices**: Choose a professional, friendly, formal, or concise tone for your rewrite.
- **Fact-preservation warnings**: Check user-specified names and recognizable dates, amounts, and links. Flagged rewrites are not saved to history.
- **Reliable generation**: Stream an unverified preview, retry temporary failures, and fall back to a second Gemini model. Rewrites are limited to 100 per user per UTC day.
- **Responsive Design**: A blue, responsive interface for desktop and mobile.
- **Custom 404 page**: A helpful page for missing URLs when Django runs with `DEBUG=False`.
- **Personalized User Experience**: User-specific session management and history tracking.
- **Database Integration**: Scalable and secure data storage with PostgreSQL.
- **Dynamic Animations**: Click the Three.js spheres on the signed-out landing page to create shockwaves. A static fallback and reduced-motion support are included.
- **History Tracking**: View past rephrased emails with timestamps.




## Tech Stack
- **Backend**: Django (Python) 
- **Frontend**: HTML, CSS, JavaScript, Three.js
- **Database**: PostgreSQL
- **API Integration**: Google Gemini (for AI-based text rephrasing)
- **Authentication**: Auth0 (Google Login and Email/Password support)



## Project Structure
```plaintext
faithful-mail/
│
├── email_app/                
│   ├── __init__.py
│   ├── forms.py              
│   ├── migrations/           
│   │   ├── __init__.py
│   │   └── 0001_initial.py  
│   ├── models.py             
│   ├── settings.py           
│   ├── templates/            
│   │   ├── history.html
│   │   └── index.html
│   ├── urls.py               
│   ├── utils/                
│   │   └── gemini.py    
│   ├── views.py              
│   └── wsgi.py               
│
├── __pycache__/             
├── .gitignore                
├── manage.py                 
├── README.md                 
├── requirements.txt          
```
## Demo

[Try FaithfulMail live](https://faithful-mail.vercel.app/)

### Home Page

The landing page features interactive blue spheres.

![FaithfulMail landing page with interactive blue spheres](login.png)

### Login and Authorization

Sign in with Google or email through Auth0.

<img src="login-continue.png" alt="FaithfulMail login form" width="45%">


### Email Workspace

Enter a message, choose a tone, and review the rephrased email.

![FaithfulMail email workspace with tone selection](dashboard.png)

### History

Review previously saved messages and rewrites.

![FaithfulMail history page showing original messages and rewrites](history-redacted.png)


## Installation

### Prerequisites
- Python 3.8+
- PostgreSQL
- A registered Auth0 account

### Steps
1. Clone the repository:
   ```bash
   git clone https://github.com/seal-000/FaithfulMail.git faithful-mail
   cd faithful-mail
   ```
2. Set up a virtual environment:
   ```bash
   python -m venv venv
   source venv/bin/activate
   ```
3. Install dependencies
   ```bash
   pip install -r requirements.txt
   ```
4. Configure environment variables: Create a ```.env``` file with the following:
   ```bash
   
   AUTH0_CLIENT_ID=your-auth0-client-id
   AUTH0_CLIENT_SECRET=your-auth0-client-secret
   AUTH0_DOMAIN=your-auth0-domain

   DB_NAME=your-database-name
   DB_USER=your-database-user
   DB_PASSWORD=your-database-password
   DB_HOST=your-database-host
   DB_PORT=your-database-port

   GEMINI_API_KEY=your-gemini-api-key
   
   ```

   For Neon, use the username and password from your Neon connection details and add
   `PGSSLMODE=require` to enforce SSL. If `DB_USER` is omitted, it defaults to `postgres`.
   Email text is sent to Google Gemini using `gemini-3.5-flash-lite`. Free-tier usage is
   subject to limits, and Google may use free-tier content to improve its products.
   The fallback model is `gemini-3.1-flash-lite`; both models must be available to
   the configured account. Temporary errors are retried twice per model, with a
   60-second network timeout per attempt. Each valid submission counts once toward
   the daily limit, including failures. The PostgreSQL-backed limit is shared across
   workers and resets at midnight UTC. A streamed preview is unverified until the
   rewrite completes and is checked; interrupted previews may not be saved.
   Streaming holds a WSGI worker during generation; deployment proxies must not
   buffer the response if live previews are desired. No background queue is required.

5. Run database migrations:
   ```bash
   python manage.py makemigrations
   python manage.py migrate
   ```
   
6. Start the development server:
   ```bash
   python manage.py runserver 3000
   ```
   

## Usage


### Login and Session

1. Navigate to the home page (```/```).
2. Login using Google or email credentials via Auth0.

### Rephrase Emails

1. After login in, use the form to input text.
2. Choose a tone (Professional is the default).
3. Optionally enter names exactly as written, one per line, then submit the form.
4. Review the rewrite and any fact warnings before using it.

The check is best-effort: it cannot identify every fact or detect changes to meaning.
Always review the generated email, including dates, amounts, names, and links.

### Fact-check evaluation

Run the local, hand-written evaluation with:

```bash
python fact_check_evaluation.py
```

It compares 40 synthetic original/rewrite pairs: 20 with an injected change
and 20 with the same intended facts. Names, dates, amounts, and links each
have five examples in each group. The checker flagged **16 of 20** changed
examples and flagged **3 of 20** unchanged examples. The four misses were
added details where the original detail was still present; the three warnings
were equivalent details written differently. Because the checker asks for exact
names and fact text, those formatting warnings are expected from its current
design.

These are curated examples, not real emails or Gemini-generated rewrites, and
the results do not measure performance on real-world messages. The evaluation
calls the fact checker directly; it does not call Gemini or test the full app.

### View History 

1. Access ```/history``` to review previously rephrased text along with original text and timestamps.


## Contributing

Contributions are welcome!
1. Fork the repository.
2. Create a new feature branch:
```bash
git checkout -b feature-name
```
3. Commit your changes and push to your fork.
4. Submit a pull request with a detailed explanation of your changes.


## License
This project is licensed under the MIT License. See the ```LICENSE``` file for details.

![MIT License](https://img.shields.io/badge/License-MIT-green.svg)



