import pandas as pd
import json
import os
import requests
import re
from dotenv import load_dotenv

load_dotenv()

def get_claude_insight(triggered_metrics, context_data, master_dims):
    api_key = os.getenv("OPENROUTER_API_KEY")
    if not api_key:
        return {"analysis": "API Key missing.", "metric_drivers": {}}

    trigger_desc = ""
    for m, wow in triggered_metrics.items():
        direction = "increase" if wow > 0 else "drop"
        trigger_desc += f"{m}: {abs(wow):.1f}% {direction}\n"

    prompt = f"""
    You are an expert AI Data Analyst. 
    The following business metrics experienced significant Week-over-Week changes exceeding a 10% variance:
    {trigger_desc}
    
    Here is the detailed Week-over-Week data breakdown across multiple dimensions for these affected metrics. 
    Note that both 'wow_pct' (percentage change) and 'vol_change' (absolute volume difference) are pre-calculated:
    {json.dumps(context_data, indent=2)}
    
    Investigate this data comprehensively to explain the root causes for these changes.
    
    CRITICAL RULES FOR SELECTING THE DRIVER:
    If the overall metric DROPPED, you MUST find the dimension with the category that had the largest negative 'vol_change' (the biggest absolute volume decrease).
    If the overall metric INCREASED, you MUST find the dimension with the category that had the largest positive 'vol_change' (the biggest absolute volume increase).
    Do NOT just look at high percentages. You must prioritize categories with large baseline counts to ensure the driver is mathematically significant to the business.
    You must select your dimension STRICTLY from this approved list: {master_dims}.
    The array must contain EXACTLY ONE string. Never output multiple dimensions for a single metric.
    
    Respond STRICTLY in the following JSON format. Do not use markdown blocks:
    {{
        "analysis": "A concise, 2-3 sentence explanation of the root causes. You MUST explicitly name the primary dimension category and state its exact percentage change and volume impact.",
        "metric_drivers": {{
            "MetricName": ["EXACTLY_ONE_DIMENSION_HERE"]
        }}
    }}
    """
    
    try:
        response = requests.post(
            url="https://openrouter.ai/api/v1/chat/completions",
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
                "HTTP-Referer": "http://localhost:5000", 
                "X-Title": "Plaud Analytics Agent" 
            },
            data=json.dumps({
                "model": "anthropic/claude-3-haiku", 
                "messages": [{"role": "user", "content": prompt}],
                "temperature": 0.0,
                "max_tokens": 500
            })
        )
        
        if response.status_code != 200:
            return {"analysis": f"API Error: {response.status_code}.", "metric_drivers": {}}
            
        result = response.json()
        content = result['choices'][0]['message']['content'].strip()
        
        json_match = re.search(r'\{.*\}', content, re.DOTALL)
        if json_match:
            content = json_match.group(0)
            
        return json.loads(content, strict=False)
        
    except Exception as e:
        return {"analysis": f"Data Parsing Error: {str(e)}", "metric_drivers": {}}

def run_automated_deep_dive(pipeline_results):
    metrics = pipeline_results['metrics']
    dfs = pipeline_results['dataframes']
    dates = pipeline_results['dates']
    
    report_lines = ["--- AI AGENT DEEP DIVE ---"]
    chart_payload = {}
    
    metric_map = {
        "Signups": {"df": dfs['users'], "date_col": "signup_at"},
        "Sessions": {"df": dfs['sessions'], "date_col": "session_start_at"},
        "Recordings": {"df": dfs['recordings'], "date_col": "created_at"},
        "Subscriptions": {"df": dfs['subscriptions'], "date_col": "started_at"}
    }
    
    master_dims = ["region", "acquisition_channel", "device_model", "os", "app_version", "plan", "language", "transcript_provider", "summary_type"]
    
    triggered_metrics = {}
    for metric_name, data in metrics.items():
        if abs(data['wow']) >= 10.0:
            triggered_metrics[metric_name] = data['wow']
    
    if not triggered_metrics:
        report_lines.append("All metrics are stable within the normal 10% variance threshold. No deep dives required.")
        return {"text": "\n".join(report_lines), "chart_data": None}
    
    report_lines.append(f"ALERT: Significant variance detected in {len(triggered_metrics)} metric(s). Triggering Claude for holistic investigation...")
    
    context_data = {}
    for metric_name in triggered_metrics.keys():
        mapping = metric_map.get(metric_name)
        if not mapping:
            continue
            
        df = mapping["df"]
        date_col = mapping["date_col"]
        
        available_dims = [dim for dim in master_dims if dim in df.columns]
        
        curr_slice = df[df[date_col].between(dates['curr_start'], dates['curr_end'])]
        prev_slice = df[df[date_col].between(dates['prev_start'], dates['prev_end'])]
        
        metric_context = {}
        for dim in available_dims:
            c_counts = curr_slice[dim].value_counts().to_dict()
            p_counts = prev_slice[dim].value_counts().to_dict()
            
            dim_summary = {}
            all_keys = set(c_counts.keys()).union(set(p_counts.keys()))
            for k in all_keys:
                p_val = int(p_counts.get(k, 0))
                c_val = int(c_counts.get(k, 0))
                
                if p_val > 0:
                    wow_pct = ((c_val - p_val) / p_val) * 100
                elif p_val == 0 and c_val > 0:
                    wow_pct = 100.0
                else:
                    wow_pct = 0.0
                    
                # The LLM will use this absolute volume change to verify mathematical significance
                dim_summary[k] = {"prev": p_val, "curr": c_val, "wow_pct": round(wow_pct, 1), "vol_change": c_val - p_val}
            metric_context[dim] = dim_summary
        
        context_data[metric_name] = metric_context
        
    agent_insight = get_claude_insight(triggered_metrics, context_data, master_dims)
    
    report_lines.append(f"Agent Diagnosis: {agent_insight.get('analysis')}")
    
    agent_drivers = agent_insight.get("metric_drivers", {})
    
    for metric in triggered_metrics.keys():
        chart_payload[metric] = []
        identified_dims = agent_drivers.get(metric, [])
        
        valid_dims = []
        actual_keys = list(context_data.get(metric, {}).keys())
        
        for d in identified_dims:
            if d in actual_keys:
                valid_dims.append(d)
            else:
                cleaned_d = d.lower().replace(" ", "_")
                if cleaned_d in actual_keys:
                    valid_dims.append(cleaned_d)
                    
        if not valid_dims:
            valid_dims = actual_keys[:1]
            
        for dim in valid_dims[:1]:
            selected_data = context_data[metric][dim]
            labels = list(selected_data.keys())
            chart_payload[metric].append({
                "title": f"Primary Driver: {dim.replace('_', ' ').upper()}",
                "labels": labels,
                "previous": [selected_data[l]["prev"] for l in labels],
                "current": [selected_data[l]["curr"] for l in labels]
            })
    
    return {
        "text": "\n".join(report_lines),
        "chart_data": chart_payload
    }