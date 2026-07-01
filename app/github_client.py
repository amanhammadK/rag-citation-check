import os
from github import Github
from .llm_client import analyze_diff

async def process_pull_request(repo_name: str, pr_number: int):
    token = os.environ.get("GITHUB_TOKEN")
    if not token:
        print("GITHUB_TOKEN not set, skipping PR processing.")
        return
    g = Github(token)
    repo = g.get_repo(repo_name)
    pr = repo.get_pull(pr_number)
    files = pr.get_files()
    for file in files:
        if file.status == "removed" or not file.patch:
            continue
        review_comments = await analyze_diff(file.filename, file.patch)
        for comment in review_comments:
            try:
                pr.create_issue_comment(f"**AI Code Review for `{file.filename}`:**\n\n{comment}")
            except Exception as e:
                print(f"Failed to post comment on {file.filename}: {e}")
