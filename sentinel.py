import os
import re
import datetime
from typing import List, Optional, Dict, Any
from pydantic import BaseModel, Field
from github import Github, Auth
from google import genai
from google.genai import types

# ---------------------------------------------------------
# Define Response Schemas using Pydantic for Gemini Output
# ---------------------------------------------------------
class MilestoneProgress(BaseModel):
    name: str = Field(description="Name of the milestone exactly as referenced in the roadmap")
    status: str = Field(description="Completion status: 'Completed', 'In Progress', 'Blocked', or 'Planned'")
    progress_percent: int = Field(description="Estimated progress percentage from 0 to 100")
    explanation: str = Field(description="Brief description of why this progress estimation was made based on commits")

class AttentionRequired(BaseModel):
    type: str = Field(description="Type of alert: 'build_failure', 'blocker', 'unassigned_issue', 'pending_review', 'stale'")
    title: str = Field(description="Title of the alert or bottleneck")
    description: str = Field(description="Detailed explanation of what needs attention and who is affected")
    suggested_assignee: Optional[str] = Field(None, description="Recommended team member to resolve this")
    suggested_assignee_reason: Optional[str] = Field(None, description="Reasoning for this recommendation based on ownership or Git history")
    issue_number: Optional[int] = Field(None, description="GitHub issue or PR number if applicable")

class SecurityFinding(BaseModel):
    severity: str = Field(description="Severity: 'High', 'Medium', or 'Low'")
    title: str = Field(description="Brief title describing the security risk or unsafe pattern")
    description: str = Field(description="Explanation of the vulnerability or architectural concern (e.g. hardcoded secrets, unsafe SQL query, missing CSRF)")
    file_path: str = Field(description="Path of the file containing the vulnerability")
    line_number: Optional[int] = Field(None, description="Estimated line number if identifiable")
    redacted_content: Optional[str] = Field(None, description="Scrubbed or redacted line snippet demonstrating the issue")

class SentinelAnalysis(BaseModel):
    summary: str = Field(description="Technical project manager's executive summary of what was accomplished and team progress over the analyzed period.")
    milestones: List[MilestoneProgress] = Field(description="List of milestones tracked against the roadmap")
    attention_required: List[AttentionRequired] = Field(description="Actionable alerts or blockers requiring intervention")
    security_findings: List[SecurityFinding] = Field(description="Code-level or architectural vulnerabilities flagged in recent modifications")

class AgentAction(BaseModel):
    type: str = Field(description="Action type: 'assign_issue', 'create_issue', 'update_roadmap', 'none'")
    issue_number: Optional[int] = Field(None, description="GitHub issue number if assigning/updating an issue")
    assignee: Optional[str] = Field(None, description="GitHub username to assign")
    label: str = Field(description="Human-readable text for the action button (e.g. 'Assign Issue #12 to @anand')")

class AgentChatResponse(BaseModel):
    thought_process: str = Field(description="Step-by-step thinking process of the agent analyzing the request and repository state.")
    response: str = Field(description="The final markdown-formatted response to the user. Supports lists, headers, bold text, etc. Be detailed and helpful.")
    actions: List[AgentAction] = Field(default=[], description="Any executable actions recommended based on the prompt.")
    diagram: Optional[str] = Field(None, description="Mermaid-compatible flowchart or sequence diagram code if requested or relevant to the user request. MUST be valid Mermaid syntax, e.g. graph TD...")

# ---------------------------------------------------------
# Local Secret Redaction Filter
# ---------------------------------------------------------
def clean_secrets(text: str) -> str:
    """
    Scrub common api keys, credentials, tokens, and SSH keys locally 
    before sending data to external AI models.
    """
    if not text:
        return ""
    
    # List of regexes for common secrets
    patterns = {
        "GitHub Token": r"(?:ghp|gho|ghu|ghs|ghr)_[a-zA-Z0-9]{36,255}",
        "Generic Bearer Token": r"Bearer\s+[a-zA-Z0-9_\-\.\~\+\/]{20,}",
        "AWS Access Key ID": r"AKIA[0-9A-Z]{16}",
        "AWS Secret Access Key": r"(?:aws_secret|aws_key|secret_key).{0,5}[0-9a-zA-Z\/+]{40}",
        "Slack Webhook URL": r"https://hooks\.slack\.com/services/[T|B][A-Z0-9_]{8}/[B][A-Z0-9_]{8}/[A-Za-z0-9_]{24}",
        "Google API Key": r"AIzaSy[A-Za-z0-9_\-]{33}",
        "Base64 Private Key": r"-----BEGIN\s+RSA\s+PRIVATE\s+KEY-----[a-zA-Z0-9\/\s+=\n]+-----END\s+RSA\s+PRIVATE\s+KEY-----",
        "Generic Password/Secret assignments": r"(?i)(password|passwd|secret|client_secret|db_password|api_key)\s*[:=]\s*['\"][^'\"]{8,}['\"]"
    }
    
    scrubbed = text
    for name, pattern in patterns.items():
        # Replace matching tokens with a redacted label
        scrubbed = re.sub(pattern, f"[REDACTED_{name.upper().replace(' ', '_')}]", scrubbed, flags=re.IGNORECASE)
        
    return scrubbed

# ---------------------------------------------------------
# Git Sentinel Core Class (Renamed to GitSenseAI)
# ---------------------------------------------------------
class GitSenseAI:
    def __init__(self, github_token: Optional[str] = None, gemini_api_key: Optional[str] = None):
        self.github_token = github_token or os.environ.get("GITHUB_TOKEN")
        self.gemini_api_key = gemini_api_key or os.environ.get("GEMINI_API_KEY")
        
        self.github_client = None
        self.ai_client = None
        
        # Initialize GitHub Client
        if self.github_token:
            try:
                auth = Auth.Token(self.github_token)
                self.github_client = Github(auth=auth)
            except Exception as e:
                print(f"Error initializing GitHub client: {e}")
                
        # Initialize Gemini Client
        if self.gemini_api_key:
            try:
                self.ai_client = genai.Client(api_key=self.gemini_api_key)
            except Exception as e:
                print(f"Error initializing Gemini client: {e}")

    def fetch_repo_data(self, repo_name: str, lookback_days: int = 2) -> Dict[str, Any]:
        """
        Fetch recent metadata from Github: Commits, PRs, Issues.
        """
        if not self.github_client:
            raise ValueError("GitHub client is not configured. Please supply a valid GITHUB_TOKEN.")
            
        repo = self.github_client.get_repo(repo_name)
        since_date = datetime.datetime.utcnow() - datetime.timedelta(days=lookback_days)
        
        data = {
            "name": repo.full_name,
            "description": repo.description or "No description",
            "commits": [],
            "issues": [],
            "prs": []
        }
        
        # 1. Fetch Commits
        try:
            commits = repo.get_commits(since=since_date)
            # Limit to last 20 for processing efficiency
            commit_count = 0
            for c in commits:
                if commit_count >= 20:
                    break
                commit_info = {
                    "sha": c.sha[:7],
                    "author": c.author.login if c.author else c.commit.author.name,
                    "message": c.commit.message.split("\n")[0],
                    "date": c.commit.author.date.isoformat(),
                    "files_changed": []
                }
                # Check brief file modifications
                for f in c.files[:5]: # Max 5 files per commit to keep token count low
                    commit_info["files_changed"].append({
                        "filename": f.filename,
                        "additions": f.additions,
                        "deletions": f.deletions,
                        "patch_summary": f.patch[:400] if f.patch else "" # Grab a snippet of the diff
                    })
                data["commits"].append(commit_info)
                commit_count += 1
        except Exception as e:
            print(f"Error fetching commits for {repo_name}: {e}")
            
        # 2. Fetch Open Issues & PRs
        try:
            # get_issues handles both issues and PRs (since PRs are issues in GitHub API)
            issues = repo.get_issues(state="open")
            issue_count = 0
            for i in issues:
                if issue_count >= 20:
                    break
                is_pr = i.pull_request is not None
                issue_info = {
                    "number": i.number,
                    "title": i.title,
                    "body": i.body[:500] if i.body else "",
                    "creator": i.user.login,
                    "assignee": i.assignee.login if i.assignee else None,
                    "is_pr": is_pr,
                    "comments_count": i.comments
                }
                
                # Fetch recent comments for context
                if i.comments > 0:
                    comments = i.get_comments()
                    issue_info["recent_comments"] = []
                    comment_count = 0
                    for c_comment in comments:
                        if comment_count >= 3:
                            break
                        issue_info["recent_comments"].append({
                            "author": c_comment.user.login,
                            "body": c_comment.body[:200]
                        })
                        comment_count += 1
                else:
                    issue_info["recent_comments"] = []
                    
                if is_pr:
                    data["prs"].append(issue_info)
                else:
                    data["issues"].append(issue_info)
                issue_count += 1
        except Exception as e:
            print(f"Error fetching issues/PRs for {repo_name}: {e}")
            
        return data

    def run_analysis(self, repo_name: str, roadmap_content: str, lookback_days: int = 2) -> Dict[str, Any]:
        """
        Main runner: fetches, scrubs secrets, and runs Gemini Analysis
        """
        # Fallback to Mock mode if keys are missing
        if not self.github_token or not self.gemini_api_key or repo_name.lower() == "demo/repo-sentinel":
            return self.run_mock_analysis(repo_name, roadmap_content)
            
        # Fetch actual data
        try:
            repo_data = self.fetch_repo_data(repo_name, lookback_days)
        except Exception as e:
            print(f"Failing back to mock data due to GitHub API error: {e}")
            return self.run_mock_analysis(repo_name, roadmap_content, error_msg=str(e))
            
        # Prepare context blocks
        commits_str = ""
        for c in repo_data["commits"]:
            commits_str += f"- Commit {c['sha']} by {c['author']} on {c['date']}: {c['message']}\n"
            for f in c["files_changed"]:
                commits_str += f"  * File {f['filename']} (+{f['additions']}, -{f['deletions']})\n"
                if f['patch_summary']:
                    commits_str += f"    Diff Snippet:\n    {f['patch_summary']}\n"
                    
        issues_str = ""
        for i in repo_data["issues"]:
            issues_str += f"- Issue #{i['number']}: '{i['title']}' (Created by: {i['creator']}, Assignee: {i['assignee'] or 'Unassigned'})\n"
            if i['recent_comments']:
                issues_str += "  Comments:\n"
                for c in i['recent_comments']:
                    issues_str += f"    * {c['author']}: {c['body']}\n"
                    
        prs_str = ""
        for p in repo_data["prs"]:
            prs_str += f"- PR #{p['number']}: '{p['title']}' (Created by: {p['creator']}, Assignee: {p['assignee'] or 'Unassigned'})\n"
            if p['recent_comments']:
                prs_str += "  Comments:\n"
                for c in p['recent_comments']:
                    prs_str += f"    * {c['author']}: {c['body']}\n"
                    
        # Apply Local Security Scrubbing
        scrubbed_commits = clean_secrets(commits_str)
        scrubbed_issues = clean_secrets(issues_str)
        scrubbed_prs = clean_secrets(prs_str)
        
        # Construct the Prompt
        prompt = f"""
Analyze the recent activity in the repository '{repo_name}' against the current project roadmap milestones and flag security, PM, and architectural insights.

--- RECENT COMMITS & DIFF METADATA ---
{scrubbed_commits or "No recent commits."}

--- OPEN ISSUES ---
{scrubbed_issues or "No open issues."}

--- OPEN PULL REQUESTS ---
{scrubbed_prs or "No open PRs."}

--- PROJECT ROADMAP ---
{roadmap_content or "No roadmap file found."}

INSTRUCTIONS:
1. Progress Summary: Group the recent commits and achievements into cohesive logical streams (e.g. "Security patches", "Dashboard widgets UI improvements") rather than a raw chronological list. Give a clear, high-level summary of what was built or fixed.
2. Roadmap Trajectory: Assess each milestone in the roadmap. Estimate its current progress percentage based on the activity. If a milestone is completed, status should be 'Completed'. If commits relate to a milestone, mark it 'In Progress' and describe the progress. If nothing has changed, keep its status.
3. Attention Required:
   - Identify blocking issues or PRs that have been sitting unassigned or waiting for feedback.
   - For unassigned issues, recommend a developer who should be assigned to it. Inspect the commit logs and determine who has edited files relevant to the issue's domain (e.g. frontend code vs database schemas) and state the reason why (e.g. "anand has authored 95% of components in static/css/").
   - Flag open PR comments indicating blockers or build failures.
4. Security Leak Sentinel:
   - Scan the commit message titles and diff snippets for security violations: exposed mock credentials, AWS key formats, bearer tokens, or structural defects (like raw SQL concatenations instead of parameterized inputs, or hardcoded dev endpoints).
   - If found, explain the hazard, state the filepath, and show the redacted code fragment.

Generate structured outputs conforming strictly to the requested schema.
"""

        import time
        max_retries = 3
        backoff_factor = 2
        
        # List of models to try in order of preference
        models_to_try = ['gemini-2.0-flash', 'gemini-1.5-flash']
        response = None
        last_error = None
        
        for model_name in models_to_try:
            for attempt in range(max_retries):
                try:
                    print(f"Calling Gemini API (Model: {model_name}, Attempt: {attempt + 1}/{max_retries})...")
                    response = self.ai_client.models.generate_content(
                        model=model_name,
                        contents=prompt,
                        config=types.GenerateContentConfig(
                            system_instruction="You are an expert AI Technical Lead and Project Manager Agent. Provide actionable, concise, and structured development team reports.",
                            response_mime_type="application/json",
                            response_schema=SentinelAnalysis,
                            temperature=0.2
                        )
                    )
                    last_error = None
                    break  # Success, exit retry loop
                except Exception as e:
                    last_error = e
                    err_msg = str(e).lower()
                    # Check if error is transient (e.g., 503 Service Unavailable, 429 Rate Limit)
                    if "503" in err_msg or "unavailable" in err_msg or "429" in err_msg or "resource_exhausted" in err_msg:
                        sleep_time = backoff_factor ** attempt
                        print(f"Transient error calling Gemini ({model_name}): {e}. Retrying in {sleep_time}s...")
                        time.sleep(sleep_time)
                    else:
                        # Non-transient error (e.g. invalid model, authentication issues), skip retries and try next model
                        print(f"Non-transient error calling Gemini ({model_name}): {e}")
                        break
            
            if response:
                break  # Successfully generated content, exit model loop
                
        if not response:
            error_msg = f"Gemini API Error after exhausting all fallbacks. Last error: {last_error}"
            print(error_msg)
            return self.run_mock_analysis(repo_name, roadmap_content, error_msg=error_msg)
            
        try:
            # The SDK parsing returns a parsed object in response.parsed, or text in response.text
            import json
            parsed_data = json.loads(response.text)
            parsed_data["live_data"] = True
            parsed_data["repo_name"] = repo_name
            return parsed_data
            
        except Exception as e:
            print(f"Error parsing Gemini response: {e}")
            return self.run_mock_analysis(repo_name, roadmap_content, error_msg=f"Error parsing Gemini response: {e}")

    def run_mock_analysis(self, repo_name: str, roadmap_content: str, error_msg: Optional[str] = None) -> Dict[str, Any]:
        """
        Generate beautiful simulated analysis when running in Demo Mode or when credentials fail.
        """
        mock_summary = "Demo Mode: "
        if error_msg:
            mock_summary += f"Running simulated sentinel due to missing or invalid credentials ({error_msg}). "
        mock_summary += "Over the past 48 hours, the development team has focused heavily on Milestone 2 (Core Analytics Dashboard). Key achievements include integrating Chart.js layout libraries, connecting traffic statistics backend aggregates, and establishing a basic secrets redaction architecture. A serious credential security hazard was caught and flagged."
        
        # Simulate Milestone parsing from roadmap
        milestones = [
            {
                "name": "Milestone 1: Authentication & User Accounts",
                "status": "Completed",
                "progress_percent": 100,
                "explanation": "All items are marked completed in the roadmap. No recent active commits needed."
            },
            {
                "name": "Milestone 2: Core Analytics Dashboard",
                "status": "In Progress",
                "progress_percent": 75,
                "explanation": "Backend APIs and Chart.js integration are finished. CSV/JSON export and scheduled email daily triggers remain outstanding."
            },
            {
                "name": "Milestone 3: Advanced PDF Reporting & Export",
                "status": "Planned",
                "progress_percent": 0,
                "explanation": "No development commits have targeted PDF templates or Slack webhooks yet."
            },
            {
                "name": "Milestone 4: Security Hardening & Penetration Prep",
                "status": "In Progress",
                "progress_percent": 25,
                "explanation": "Work started due to high priority secret leakage caught in the latest commit diffs."
            }
        ]
        
        attention_required = [
            {
                "type": "unassigned_issue",
                "title": "Unassigned Issue #14: Connection timeouts on real-time traffic statistics API",
                "description": "The analytics endpoint is experiencing frequent timeouts under high concurrent load. The issue has been open for 3 days with no updates.",
                "suggested_assignee": "vishal",
                "suggested_assignee_reason": "vishal is the primary author of the core networking layers and has written 80% of the API wrapper functions.",
                "issue_number": 14
            },
            {
                "type": "pending_review",
                "title": "PR #12: Feature: add CSV/JSON data export button to analytics widget",
                "description": "PR is blocked waiting for review approval. Tests are passing, but structural feedback was left on formatting utils.",
                "suggested_assignee": "anand",
                "suggested_assignee_reason": "You are the repository owner and requested reviewer for frontend user interface changes.",
                "issue_number": 12
            }
        ]
        
        security_findings = [
            {
                "severity": "High",
                "title": "Exposed Google Cloud API Key in configuration settings",
                "description": "A Google API key was found committed in plaintext within config.js during a dashboard widget initialization. The commit has been locally scrubbed by the Sentinel privacy gateway.",
                "file_path": "static/js/config.js",
                "line_number": 14,
                "redacted_content": "const GEMINI_KEY = '[REDACTED_GOOGLE_API_KEY]';"
            },
            {
                "severity": "Medium",
                "title": "SQL String Concatenation Vulnerability in stats query generator",
                "description": "Found a raw SQL query generated via string interpolation (f-string) based on the user-supplied date parameter. This is susceptible to SQL injection attacks.",
                "file_path": "database/stats_queries.py",
                "line_number": 42,
                "redacted_content": "query = f\"SELECT * FROM metrics WHERE user_id = {uid} AND range = '{date_range}'\""
            }
        ]
        
        return {
            "live_data": False,
            "repo_name": repo_name if repo_name else "demo/repo-sentinel",
            "summary": mock_summary,
            "milestones": milestones,
            "attention_required": attention_required,
            "security_findings": security_findings
        }

    def assign_issue(self, repo_name: str, issue_number: int, assignee: str) -> bool:
        """
        Assigns an issue on Github using PyGithub.
        """
        if not self.github_client:
            print("Demo Mode: Issue assignment simulated.")
            return True
            
        try:
            repo = self.github_client.get_repo(repo_name)
            issue = repo.get_issue(number=issue_number)
            issue.edit(assignees=[assignee])
            return True
        except Exception as e:
            print(f"Error assigning issue #{issue_number} to {assignee} in {repo_name}: {e}")
            return False

    def run_agent_chat(self, repo_name: str, user_message: str, roadmap_content: str) -> Dict[str, Any]:
        """
        Runs the interactive agent chat interface, feeding repo details to Gemini.
        """
        if not self.github_token or not self.gemini_api_key or repo_name.lower() == "demo/repo-sentinel":
            return self.run_mock_agent_chat(repo_name, user_message, roadmap_content)

        # Fetch live repo details
        try:
            repo_data = self.fetch_repo_data(repo_name, lookback_days=7)
        except Exception as e:
            print(f"Fallback to mock agent chat due to Github API error: {e}")
            return self.run_mock_agent_chat(repo_name, user_message, roadmap_content, error_msg=str(e))

        # Format context
        commits_str = ""
        contributors = set()
        for c in repo_data["commits"]:
            commits_str += f"- Commit {c['sha']} by {c['author']} ({c['date']}): {c['message']}\n"
            if c['author']:
                contributors.add(c['author'])

        issues_str = ""
        for i in repo_data["issues"]:
            issues_str += f"- Issue #{i['number']}: '{i['title']}' (Creator: {i['creator']}, Assignee: {i['assignee'] or 'Unassigned'})\n"

        prs_str = ""
        for p in repo_data["prs"]:
            prs_str += f"- PR #{p['number']}: '{p['title']}' (Creator: {p['creator']}, Assignee: {p['assignee'] or 'Unassigned'})\n"

        # Apply Local Security Scrubbing
        scrubbed_commits = clean_secrets(commits_str)
        scrubbed_issues = clean_secrets(issues_str)
        scrubbed_prs = clean_secrets(prs_str)

        prompt = f"""
You are gitSense AI, the active repository orchestration agent. Analyze the user's query in the context of the repository's status, open issues, PRs, and the project roadmap.

--- USER PROMPT ---
{user_message}

--- REPOSITORY STATUS ({repo_name}) ---
Contributors: {', '.join(contributors) or 'None identified in recent commits'}

Commits (Last 7 Days):
{scrubbed_commits or "No recent commits."}

Open Issues:
{scrubbed_issues or "No open issues."}

Open PRs:
{scrubbed_prs or "No open PRs."}

Roadmap milestones:
{roadmap_content or "No roadmap loaded."}

--- INSTRUCTIONS ---
1. Respond to the user's query thoroughly using the context.
2. In the "thought_process" field, explain step-by-step how you analyzed the request and what repository data you are examining.
3. In the "response" field, provide a markdown-formatted response answering their request.
4. If they requested an architecture diagram, flow chart, or if it would be helpful, provide a valid Mermaid diagram string (e.g., "graph TD\\n  A[Start] --> B[End]") in the "diagram" field.
5. If the user wants to assign an issue, or if you suggest assigning a task based on the conversation, include a suggested action of type "assign_issue" in the "actions" array (e.g., type="assign_issue", issue_number=14, assignee="vishal", label="Assign Issue #14 to @vishal").
"""

        import time
        import json
        max_retries = 3
        backoff_factor = 2
        models_to_try = ['gemini-2.0-flash', 'gemini-1.5-flash']
        
        parsed_data = None
        last_error = None

        # Pass 1: Try with schema
        for model_name in models_to_try:
            for attempt in range(max_retries):
                try:
                    print(f"Calling Gemini Chat API (Model: {model_name}, Attempt: {attempt + 1}/{max_retries})...")
                    response = self.ai_client.models.generate_content(
                        model=model_name,
                        contents=prompt,
                        config=types.GenerateContentConfig(
                            system_instruction="You are gitSense AI, an expert AI Tech Lead & repository assistant. Always respond with helpful information and markdown formatting.",
                            response_mime_type="application/json",
                            response_schema=AgentChatResponse,
                            temperature=0.3
                        )
                    )
                    
                    # Try to retrieve data
                    if response.text and response.text.strip():
                        text = response.text.strip()
                        if text.startswith("```"):
                            text = re.sub(r"^```(?:json)?\n", "", text)
                            text = re.sub(r"\n```$", "", text)
                        parsed_data = json.loads(text)
                    elif hasattr(response, 'parsed') and response.parsed:
                        if hasattr(response.parsed, 'model_dump'):
                            parsed_data = response.parsed.model_dump()
                        else:
                            parsed_data = response.parsed.dict()
                            
                    if parsed_data:
                        last_error = None
                        break  # Successfully parsed, exit retry loop
                    else:
                        print(f"Model {model_name} returned empty text or failed to parse.")
                except Exception as e:
                    last_error = e
                    err_msg = str(e).lower()
                    print(f"Error on model {model_name} attempt {attempt + 1}: {e}")
                    if "503" in err_msg or "unavailable" in err_msg or "429" in err_msg or "resource_exhausted" in err_msg:
                        sleep_time = backoff_factor ** attempt
                        time.sleep(sleep_time)
                    else:
                        break  # Non-transient error, try next model
            if parsed_data:
                break  # Exit model loop

        # Pass 2: Fallback without schema if Pass 1 failed
        if not parsed_data:
            print("Pass 1 (schema) failed or returned empty. Executing Pass 2 (raw JSON prompt without schema)...")
            prompt_no_schema = prompt + """
IMPORTANT: Your response MUST be a valid JSON object matching the following structure:
{
  "thought_process": "Your step by step reasoning explaining how you analyzed the request and repository data",
  "response": "Your detailed markdown formatted response to the user's prompt",
  "actions": [
     {
       "type": "assign_issue",
       "issue_number": 14,
       "assignee": "vishal",
       "label": "Assign Issue #14 to @vishal"
     }
  ],
  "diagram": "Mermaid flowchart diagram code if requested or relevant (e.g. graph TD...)"
}
Do not wrap your output in anything other than raw JSON.
"""
            for model_name in models_to_try:
                try:
                    print(f"Calling Gemini Chat API without schema (Model: {model_name})...")
                    response = self.ai_client.models.generate_content(
                        model=model_name,
                        contents=prompt_no_schema,
                        config=types.GenerateContentConfig(
                            system_instruction="You are gitSense AI, an expert AI Tech Lead & repository assistant. Always respond in raw JSON.",
                            response_mime_type="application/json",
                            temperature=0.3
                        )
                    )
                    if response.text and response.text.strip():
                        text = response.text.strip()
                        if text.startswith("```"):
                            text = re.sub(r"^```(?:json)?\n", "", text)
                            text = re.sub(r"\n```$", "", text)
                        parsed_data = json.loads(text)
                        if parsed_data:
                            last_error = None
                            break
                except Exception as e:
                    print(f"Error without schema on {model_name}: {e}")
                    last_error = e

        if not parsed_data:
            error_msg = f"Gemini API returned empty text or failed to parse. Last error: {last_error}"
            print(error_msg)
            return self.run_mock_agent_chat(repo_name, user_message, roadmap_content, error_msg=error_msg)

        parsed_data["live_data"] = True
        return parsed_data

    def run_mock_agent_chat(self, repo_name: str, user_message: str, roadmap_content: str, error_msg: Optional[str] = None) -> Dict[str, Any]:
        """
        Runs a smart simulated mock response for the agent chat when in Demo mode.
        """
        msg = user_message.lower()
        
        # 1. Default responses
        thought = "Mock Agent Reasoning: User is running in Demo Mode. Intercepted prompt to simulate high-fidelity response."
        response_text = ""
        actions = []
        diagram = None
        
        if "contributor" in msg or "commit" in msg or "who did" in msg or "changed" in msg:
            thought += " User requested contributor or commit summary. Simulating repository git logs."
            response_text = """### 👥 Repository Contributors & Contributions

Here is a summary of recent repository changes:

* **@vishal** (Active over the last 3 days)
  * Added core network layers and initial traffic stats endpoints (`api/stats.py`).
  * Outstanding task: experiencing 503 timeouts under high loads (Issue #14).
* **@anand** (Repository Owner)
  * Set up authentication logic, JWT integration, and frontend components in `style.css` / `index.html`.
  * Outstanding task: requested reviewer for CSV/JSON analytics exporter (PR #12).
* **@sara** (Security Specialist)
  * Audited SQL injection parameters and identified hardcoded keys in `config.js`.
"""
            actions = [
                {"type": "assign_issue", "issue_number": 14, "assignee": "vishal", "label": "Assign Issue #14 to @vishal"},
                {"type": "assign_issue", "issue_number": 12, "assignee": "anand", "label": "Assign PR #12 review to @anand"}
            ]
            
        elif "diagram" in msg or "architecture" in msg or "flow" in msg:
            thought += " User requested an architecture diagram. Generating Mermaid flowchart."
            response_text = """### 📐 gitSense AI Architecture Flow

Here is a conceptual flow diagram of gitSense AI's agent pipeline:

* **Local Scrubber**: Commits are automatically parsed and redacted locally for credentials before submission.
* **Gemini Analysis Engine**: Scanned logs and raw roadmap markdown are structured and evaluated.
* **Orchestration Panel**: Interactive buttons and chats let you directly dispatch actions back to GitHub.
"""
            diagram = """graph TD
    A[Local Code Repository] -->|Fetch Diffs/Commits| B[Git Scrubber]
    B -->|Redact Credentials| C[Clean Context]
    C -->|Analyze roadmap.md| D[Gemini LLM]
    D -->|Structured Output| E[gitSense AI Dashboard]
    E -->|Interactive Chat Console| F[Assign tasks & Trigger Github API]
    F -->|Webhook / API| A
    style B fill:#8a2be2,stroke:#fff,stroke-width:2px,color:#fff
    style D fill:#3b82f6,stroke:#fff,stroke-width:2px,color:#fff
    style E fill:#10b981,stroke:#fff,stroke-width:2px,color:#fff
"""
            
        elif "improvement" in msg or "next step" in msg or "further" in msg or "what to do" in msg:
            thought += " User requested project improvements. Extracting from milestones."
            response_text = """### 💡 Recommended Improvements

Based on roadmap milestones and scanning metrics, here are your next steps:

1. **Fix SQL Injection in `database/stats_queries.py` (Line 42)**
   * Avoid raw string concatenations like `f"SELECT ... user_id = {uid}"`.
   * Use parameterized queries to prevent SQL injections.
2. **Complete CSV/JSON Data Export (Milestone 2)**
   * Approve PR #12 to add the user interface buttons to the dashboard layout.
3. **Configure Scheduled Email Daily Triggers**
   * Set up a celery task or cron-based scheduler.
"""
            actions = [
                {"type": "assign_issue", "issue_number": 12, "assignee": "anand", "label": "Assign PR #12 UI to @anand"}
            ]
            
        elif "assign" in msg:
            # Match regex to extract issue number and assignee
            issue_match = re.search(r"issue\s*#?(\d+)", msg)
            assignee_match = re.search(r"to\s*@?([a-zA-Z0-9_\-]+)", msg)
            
            issue_num = int(issue_match.group(1)) if issue_match else 14
            assignee = assignee_match.group(1) if assignee_match else "vishal"
            
            thought += f" User requested assignment command: Issue #{issue_num} to @{assignee}."
            response_text = f"Sure! I have generated an executable task assignment action to assign **Issue #{issue_num}** to **@{assignee}**."
            actions = [
                {"type": "assign_issue", "issue_number": issue_num, "assignee": assignee, "label": f"Approve: Assign Issue #{issue_num} to @{assignee}"}
            ]
            
        else:
            response_text = f"""Hello! I am gitSense AI, your repository security and project orchestration agent. 

I see you asked: *"{user_message}"*

Here are some things you can ask me to do in **Demo Mode**:
* **"Show me the architecture diagram"** (Renders a Mermaid visual flow)
* **"Who are the contributors?"** (Lists team members and their contributions)
* **"What are the next improvements?"** (Extracts logical streams of tasks from your roadmap)
* **"Assign issue #14 to vishal"** (Generates interactive workflow action button)
"""
            if error_msg:
                response_text += f"\n\n*(Note: Simulated response due to: `{error_msg}`)*"
                
        return {
            "live_data": False,
            "thought_process": thought,
            "response": response_text,
            "actions": actions,
            "diagram": diagram
        }

