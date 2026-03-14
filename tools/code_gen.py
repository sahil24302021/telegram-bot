import subprocess
from pathlib import Path
from tools.files import create_file, create_project_folder, DESKTOP

def _ask_ai_for_code(prompt: str, api_key: str, model: str = "gemini-2.0-flash") -> str:
    """Ask Gemini to generate code."""
    try:
        from google import genai
        from google.genai import types
        client = genai.Client(api_key=api_key)
        resp = client.models.generate_content(
            model=model,
            contents=[{"role": "user", "parts": [{"text": prompt}]}],
            config=types.GenerateContentConfig(
                temperature=0.3,
                max_output_tokens=4000,
            )
        )
        return resp.text.strip()
    except Exception as e:
        return f"# Error generating code: {e}"

def generate_landing_page(
    name: str,
    description: str,
    api_key: str,
    save_to: str = ""
) -> tuple[bool, str, str]:
    """
    Generate a complete landing page (HTML + CSS + JS).
    Returns (success, folder_path, message)
    """
    folder_name = name.lower().replace(" ", "_") + "_website"
    base = Path(save_to) if save_to else DESKTOP
    folder = base / folder_name

    ok, folder_path = create_project_folder(folder_name, base)
    if not ok:
        return False, "", "❌ Failed to create project folder"

    folder = Path(folder_path)

    # Generate HTML
    html_prompt = f"""Create a stunning, modern, complete HTML landing page for: {name}
Description: {description}

Requirements:
- Single HTML file with embedded CSS and JS
- Modern design with gradients, animations, glassmorphism
- Responsive (mobile-friendly)
- Sections: Hero, Features, About, Contact
- Use Google Fonts (Inter or Poppins)
- Smooth scroll animations
- Professional color scheme

Output ONLY the HTML code, no explanation."""

    html_code = _ask_ai_for_code(html_prompt, api_key)

    # Clean code block markers if present
    if "```html" in html_code:
        html_code = html_code.split("```html")[1].split("```")[0].strip()
    elif "```" in html_code:
        html_code = html_code.split("```")[1].split("```")[0].strip()

    html_path = folder / "index.html"
    ok_html, _ = create_file(str(html_path), html_code)

    if ok_html:
        return True, folder_path, f"✅ Landing page created at:\n{folder_path}/index.html"
    return False, folder_path, "❌ Failed to write HTML file"


def generate_python_script(
    description: str,
    filename: str,
    api_key: str,
    save_to: str = ""
) -> tuple[bool, str, str]:
    """
    Generate a Python script based on description.
    Returns (success, file_path, message)
    """
    prompt = f"""Write a complete, working Python script for: {description}

Requirements:
- Clean, well-commented code
- Handle errors gracefully
- Include a main() function
- Add docstrings

Output ONLY the Python code, no explanation."""

    code = _ask_ai_for_code(prompt, api_key)

    if "```python" in code:
        code = code.split("```python")[1].split("```")[0].strip()
    elif "```" in code:
        code = code.split("```")[1].split("```")[0].strip()

    base = Path(save_to) if save_to else DESKTOP
    if not filename.endswith(".py"):
        filename += ".py"
    path = base / filename

    ok, file_path = create_file(str(path), code)
    if ok:
        return True, file_path, f"✅ Python script saved to:\n{file_path}"
    return False, "", "❌ Failed to create Python script"


def open_project_in_vscode(folder_path: str) -> str:
    """Open a folder in VS Code."""
    from tools.system import open_vscode
    return open_vscode(folder_path)


def create_full_project(
    project_type: str,
    name: str,
    description: str,
    api_key: str
) -> tuple[bool, str, list[str]]:
    """
    Create a full project structure.
    project_type: 'landing_page', 'python_script', 'react_app', etc.
    Returns (success, folder_path, list_of_created_files)
    """
    created_files = []

    if project_type in ["landing_page", "website", "html"]:
        ok, folder, msg = generate_landing_page(name, description, api_key)
        if ok:
            created_files.append(f"{folder}/index.html")
        return ok, folder, created_files

    elif project_type in ["python", "script", "python_script"]:
        filename = name.lower().replace(" ", "_") + ".py"
        ok, path, msg = generate_python_script(description, filename, api_key)
        if ok:
            created_files.append(path)
        return ok, str(DESKTOP), created_files

    else:
        # Generic project folder
        folder_name = name.lower().replace(" ", "_")
        ok, folder_path = create_project_folder(folder_name)
        # Create a README
        readme_content = f"# {name}\n\n{description}\n\nCreated by JARVIS 2.0"
        readme_path = Path(folder_path) / "README.md"
        create_file(str(readme_path), readme_content)
        created_files.append(str(readme_path))
        return ok, folder_path, created_files
