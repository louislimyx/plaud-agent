from flask import Flask, render_template, jsonify, request
import pandas as pd
import os
from datetime import datetime, timedelta 

# Import your helper scripts
from task1_wbr import run_wbr_pipeline
from task2_deep_dive import run_automated_deep_dive
from task3_verification import run_self_verification_loop

app = Flask(__name__)

def get_available_weeks():
    """Generates a list of the past 10 weeks (starting Mondays) from the current date."""
    # Get today's date
    today = datetime.now()
    
    # Calculate the Monday of the current week (weekday() returns 0 for Monday)
    current_monday = today - timedelta(days=today.weekday())
    
    # Generate the past 10 Mondays, sorted from newest to oldest
    recent_weeks = []
    for i in range(10):
        past_monday = current_monday - timedelta(weeks=i)
        recent_weeks.append(past_monday.strftime('%Y-%m-%d'))
    
    # Always include Feb 23 2026 for assignment purpose
    assignment_date = '2026-02-23'
    if assignment_date not in recent_weeks:
        recent_weeks.append(assignment_date)
        # Resort the list to maintain newest-to-oldest chronological order
        recent_weeks.sort(reverse=True)
        
    return recent_weeks

@app.route('/')
def index():
    dates = get_available_weeks()
    return render_template('index.html', dates=dates)

@app.route('/api/generate', methods=['POST'])
def generate_report():
    data = request.json
    start_date_str = data.get('date')
    
    # 1. Date Math
    wbr_start = pd.to_datetime(start_date_str)
    wbr_end = wbr_start + timedelta(days=6)
    prev_start = wbr_start - timedelta(days=7)
    prev_end = wbr_end - timedelta(days=7)

    # 2. Pipeline & Joins
    pipeline_results = run_wbr_pipeline(
        "data/", wbr_start, wbr_end, prev_start, prev_end
    )
    
    # 3. Deep Dive 
    deep_dive_results = run_automated_deep_dive(pipeline_results)
    
    # 4. Two-Phase Verification (Math + Narrative)
    final_report = run_self_verification_loop(
        deep_dive_results['text'],
        pipeline_results,
        max_iterations=2
    )
    
    return jsonify({
        "metrics": pipeline_results['metrics'],
        "agent_report": final_report,
        "chart_data": deep_dive_results['chart_data']
    })

if __name__ == '__main__':
    app.run(debug=True)