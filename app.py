import os
from flask import Flask, request, jsonify, render_template, send_from_directory
from dotenv import load_dotenv
from sentinel import GitSenseAI

# Load initial environment variables from .env if present
ENV_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), '.env')
if os.path.exists(ENV_PATH):
    load_dotenv(ENV_PATH)

app = Flask(__name__, template_folder='templates', static_folder='static')

# Ensure directories exist
os.makedirs(os.path.join(app.root_path, 'templates'), exist_ok=True)
os.makedirs(os.path.join(app.root_path, 'static'), exist_ok=True)
os.makedirs(os.path.join(app.root_path, 'static', 'css'), exist_ok=True)
os.makedirs(os.path.join(app.root_path, 'static', 'js'), exist_ok=True)

ROADMAP_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'roadmap.md')

def save_env_values(github_token: str, gemini_key: str, repo_list: str):
    """Save configuration keys and repo list to .env file and update active process env."""
    lines = []
    # Retain other environment variables if any, otherwise overwrite
    lines.append(f"GITHUB_TOKEN={github_token}\n")
    lines.append(f"GEMINI_API_KEY={gemini_key}\n")
    lines.append(f"SENTINEL_REPOS={repo_list}\n")
    
    with open(ENV_PATH, 'w') as f:
        f.writelines(lines)
        
    # Update current runtime environment
    os.environ["GITHUB_TOKEN"] = github_token
    os.environ["GEMINI_API_KEY"] = gemini_key
    os.environ["SENTINEL_REPOS"] = repo_list

def mask_token(token: str) -> str:
    """Mask credentials for secure transmission to frontend."""
    if not token:
        return ""
    if len(token) <= 8:
        return "****"
    return f"{token[:4]}...{token[-4:]}"

@app.route('/')
def index():
    return render_template('index.html')

@app.route('/api/config', methods=['GET', 'POST'])
def config_route():
    if request.method == 'GET':
        gh_token = os.environ.get("GITHUB_TOKEN", "")
        gemini_key = os.environ.get("GEMINI_API_KEY", "")
        repos_str = os.environ.get("SENTINEL_REPOS", "demo/repo-sentinel")
        
        return jsonify({
            "github_token_masked": mask_token(gh_token),
            "github_token_configured": bool(gh_token),
            "gemini_api_key_masked": mask_token(gemini_key),
            "gemini_api_key_configured": bool(gemini_key),
            "repos": [r.strip() for r in repos_str.split(",") if r.strip()]
        })
    else:
        # POST: Save config
        data = request.json or {}
        gh_token = data.get("github_token", "").strip()
        gemini_key = data.get("gemini_api_key", "").strip()
        repos = data.get("repos", [])
        
        # If the token passed is masked, we don't overwrite the existing real one
        current_gh = os.environ.get("GITHUB_TOKEN", "")
        current_gemini = os.environ.get("GEMINI_API_KEY", "")
        
        # Determine final token values
        final_gh = current_gh if "..." in gh_token else gh_token
        final_gemini = current_gemini if "..." in gemini_key else gemini_key
        
        repos_str = ",".join(repos)
        save_env_values(final_gh, final_gemini, repos_str)
        
        return jsonify({"status": "success", "message": "Configuration updated successfully"})

@app.route('/api/roadmap', methods=['GET', 'POST'])
def roadmap_route():
    if request.method == 'GET':
        content = ""
        if os.path.exists(ROADMAP_PATH):
            with open(ROADMAP_PATH, 'r', encoding='utf-8') as f:
                content = f.read()
        return jsonify({"content": content})
    else:
        # POST: Update roadmap
        data = request.json or {}
        content = data.get("content", "")
        with open(ROADMAP_PATH, 'w', encoding='utf-8') as f:
            f.write(content)
        return jsonify({"status": "success", "message": "Roadmap updated successfully"})

@app.route('/api/analyze', methods=['POST'])
def analyze_route():
    data = request.json or {}
    repo_name = data.get("repo_name", "demo/repo-sentinel").strip()
    
    # Read roadmap content
    roadmap_content = ""
    if os.path.exists(ROADMAP_PATH):
        with open(ROADMAP_PATH, 'r', encoding='utf-8') as f:
            roadmap_content = f.read()
            
    # Instantiate Sentinel
    gh_token = os.environ.get("GITHUB_TOKEN", "")
    gemini_key = os.environ.get("GEMINI_API_KEY", "")
    
    sentinel = GitSenseAI(github_token=gh_token, gemini_api_key=gemini_key)
    analysis = sentinel.run_analysis(repo_name, roadmap_content)
    
    return jsonify(analysis)

@app.route('/api/assign', methods=['POST'])
def assign_route():
    data = request.json or {}
    repo_name = data.get("repo_name", "").strip()
    issue_number = data.get("issue_number")
    assignee = data.get("assignee", "").strip()
    
    if not repo_name or not issue_number or not assignee:
        return jsonify({"status": "error", "message": "Missing required fields"}), 400
        
    gh_token = os.environ.get("GITHUB_TOKEN", "")
    gemini_key = os.environ.get("GEMINI_API_KEY", "")
    
    sentinel = GitSenseAI(github_token=gh_token, gemini_api_key=gemini_key)
    success = sentinel.assign_issue(repo_name, int(issue_number), assignee)
    
    if success:
        return jsonify({"status": "success", "message": f"Successfully assigned Issue #{issue_number} to {assignee}"})
    else:
        return jsonify({"status": "error", "message": "Failed to assign issue on GitHub. Check logs or permissions."}), 500

@app.route('/api/agent/chat', methods=['POST'])
def agent_chat_route():
    try:
        data = request.json or {}
        repo_name = data.get("repo_name", "demo/repo-sentinel").strip()
        user_message = data.get("message", "").strip()
        
        if not user_message:
            return jsonify({"status": "error", "message": "Message is required"}), 400
            
        # Read roadmap content
        roadmap_content = ""
        if os.path.exists(ROADMAP_PATH):
            with open(ROADMAP_PATH, 'r', encoding='utf-8') as f:
                roadmap_content = f.read()
                
        gh_token = os.environ.get("GITHUB_TOKEN", "")
        gemini_key = os.environ.get("GEMINI_API_KEY", "")
        
        sentinel = GitSenseAI(github_token=gh_token, gemini_api_key=gemini_key)
        chat_response = sentinel.run_agent_chat(repo_name, user_message, roadmap_content)
        
        return jsonify(chat_response)
    except Exception as e:
        import traceback
        traceback.print_exc()
        return jsonify({"status": "error", "message": f"Server Error: {str(e)}"}), 500

if __name__ == '__main__':
    print("Starting gitSense AI server at http://127.0.0.1:5000...")
    app.run(host='127.0.0.1', port=5000, debug=True)
