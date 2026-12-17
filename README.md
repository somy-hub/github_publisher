# GitHub Publisher CLI

An automated command-line utility powered by Google's Gemini AI that scans codebases, generates recruiter-ready `README.md` files and project descriptions, initializes Git repositories, and publishes projects directly to GitHub.

## Key Features

- **Automated Repository Scanning**: Recursively inspects file trees and source snippets while ignoring build artifacts and sensitive directories.
- **AI-Driven Documentation**: Integrates with the Google GenAI SDK (`gemini-3.6-flash`) to generate structured project descriptions, tech stack lists, and README files.
- **Smart Git Setup**: Automatically creates missing standard `.gitignore` files and initializes Git tracking.
- **One-Command Publishing**: Streamlines GitHub repository creation and initial push using Git and GitHub CLI.

## Tech Stack

- **Language**: Python 3.10+
- **AI Integration**: Google GenAI SDK (`google-genai`)
- **Version Control Tools**: Git, GitHub CLI (`gh`)

## Project Structure

```
github_publisher/
├── .gitignore          # Default ignores for Python and environment files
└── github_publisher.py # Main script containing scanning, AI generation, and publisher logic
```

## Setup & Usage Instructions

### Prerequisites

1. **Python 3.10+** installed.
2. **GitHub CLI (`gh`)** installed and authenticated (`gh auth login`).
3. A **Google Gemini API Key**.

### Installation

1. Clone this repository:
   ```bash
   git clone https://github.com/somy-hub/github_publisher.git
   cd github_publisher
   ```

2. Install the required Python packages:
   ```bash
   pip install google-genai
   ```

3. Set your Gemini API key in your environment variables:

   - **Windows (PowerShell)**:
     ```powershell
     $env:GEMINI_API_KEY="your_gemini_api_key"
     ```
   - **Linux / macOS**:
     ```bash
     export GEMINI_API_KEY="your_gemini_api_key"
     ```

### Running the Tool

Pass the target project folder directory to the publisher script:

```bash
python github_publisher.py /path/to/your/target-project
```

The script will analyze your target folder, generate documentation, initialize Git if necessary, and prompt to publish the repository to GitHub.
