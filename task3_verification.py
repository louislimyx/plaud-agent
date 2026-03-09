import json
import os
import requests
from dotenv import load_dotenv

load_dotenv()

def verify_metrics_math(pipeline_results):
    metrics = pipeline_results['metrics']
    errors = []
    checks = []

    for metric_name, values in metrics.items():
        curr = values['current']
        prev = values['prev']
        wow = values['wow']
        
        expected_wow = round(((curr - prev) / prev * 100), 1) if prev > 0 else 0.0
        
        status = "PASS" if abs(wow - expected_wow) < 0.2 else "FAIL"
        
        checks.append({
            "metric": metric_name, 
            "curr": curr, 
            "prev": prev,
            "reported_wow": wow, 
            "expected_wow": expected_wow, 
            "status": status
        })
        
        if status == "FAIL":
            errors.append(f"{metric_name}: reported WoW={wow}%, expected={expected_wow}%")

    return {"all_correct": len(errors) == 0, "checks": checks, "errors": errors}

def run_self_verification_loop(deep_dive_text, pipeline_results, max_iterations=2):
    math_check = verify_metrics_math(pipeline_results)
    
    if not math_check["all_correct"]:
        error_str = ", ".join(math_check['errors'])
        return f"CRITICAL PIPELINE ERROR: Math Verification Failed. Halting AI analysis. Details: {error_str}"

    ground_truth_lines = ["Verified Ground Truth:"]
    for check in math_check["checks"]:
        ground_truth_lines.append(f"- {check['metric']}: Current={check['curr']}, Previous={check['prev']}, WoW={check['expected_wow']}%")
    
    ground_truth_str = "\n".join(ground_truth_lines)

    api_key = os.getenv("OPENROUTER_API_KEY")
    if not api_key:
        return deep_dive_text + "\n\n(System Note: LLM Narrative Verification skipped due to missing API key. Math is verified.)"

    prompt = f"""
    You are an expert AI Data Auditor for the analytics team.
    Review the following analytical narrative for absolute consistency with the verified ground-truth numbers provided below.

    {ground_truth_str}

    Narrative to Review:
    {deep_dive_text}

    Check if the narrative contradicts the ground truth in any way. 
    - If perfectly accurate, return EXACTLY the original narrative text. 
    - If there are hallucinated numbers or contradictions, rewrite the narrative to correct them.
    
    CRITICAL RULE: Output ONLY the final report text. Absolutely NO conversational filler, introductory confirmations, or meta-commentary. Do NOT say "The narrative is consistent." Just output the raw report.
    """

    try:
        response = requests.post(
            url="https://openrouter.ai/api/v1/chat/completions",
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
                "HTTP-Referer": "https://github.com/louislim/plaud-agent",
                "X-Title": "Plaud Analytics Agent"
            },
            data=json.dumps({
                "model": "anthropic/claude-3-haiku",
                "messages": [{"role": "user", "content": prompt}],
                "temperature": 0.0,
                "max_tokens": 800
            })
        )

        if response.status_code == 200:
            result = response.json()
            verified_text = result['choices'][0]['message']['content'].strip()
            
            final_output = "Verified by AI Auditor: Math and narrative are consistent with raw data\n\n" + verified_text
            return final_output
        else:
            return deep_dive_text + f"\n\n(System Note: LLM Verification API Error {response.status_code}. Math is verified.)"
            
    except Exception as e:
        return deep_dive_text + f"\n\n(System Note: LLM Verification Exception {str(e)}. Math is verified.)"