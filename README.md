# PLAUD AI Agent: Automated WBR Dashboard

## Overview

This project is an end-to-end, production-ready AI Analytics Agent designed to generate Weekly Business Reviews for Plaud's hardware and software ecosystem. Transitioning beyond a static Python script, this solution is deployed as a sleek, locally-hosted Flask web application. It automatically cleans raw relational data, calculates critical business metrics, and leverages Anthropic's Claude 3 via OpenRouter to autonomously diagnose metric drops and self-verify its own mathematical outputs. Stakeholders can view the interactive dashboard or generate a perfectly scaled, Plaud-branded PDF snapshot with a single click.

## Architecture & Tech Stack

The backend is powered by Python, Flask, Pandas for ETL and aggregations, and the requests library for API networking. The frontend utilizes HTML5, Tailwind CSS styled with a Plaud monochrome theme, Chart.js for data visualization, and html2pdf.js for dynamic PDF exports. The AI reasoning engine relies on Anthropic's claude-3-haiku via OpenRouter, chosen specifically for its high-speed, cost-effective JSON generation and strict logic adherence.

## Data Management

To run this pipeline, you must create a folder named exactly "data" in the root directory of the project. You must place the seven required CSV files ("users.csv", "devices.csv", "app_sessions.csv", "recordings.csv", "subscriptions.csv", "transcriptions.csv", and "summaries.csv") inside this "data" folder before initiating the application. The Flask backend is programmatically hardcoded to target this directory for all data ingestion.

## Approach & Core Assumptions

A foundational assumption in this architecture is that analyzing isolated event data without user context severely limits the depth of any root-cause investigation. To solve this, the approach focuses on constructing a highly enriched, unified user profile before aggregating any metrics. This profile consolidates key dimensional factors from across the entire ecosystem, demanding two distinct statistical strategies to handle the reality of how users interact with hardware and software over time.

Handling stateful, timestamped data requires practical problem-solving to address slowly changing dimensions. Users frequently upgrade their phones, update their operating systems, or switch subscription tiers. To ensure the AI agent correlates current behavior with active states, the pipeline sorts the devices, app sessions, and subscriptions tables chronologically. It extracts only the most recently recorded device model, operating system, app version, and subscription plan for each user, preventing legacy data from skewing the analysis.

Handling behavioral engagement data requires capturing a user's primary preferences. Because a single user might generate recordings in multiple languages or utilize different transcript providers and summary templates, extracting the absolute latest entry might capture an outlier event. To accurately model user behavior, the pipeline groups the recordings, transcriptions, and summaries tables by user ID and calculates the statistical mode. This securely maps the user's most frequently utilized language, preferred provider, and dominant template type to their core profile.

Once this comprehensive profile is built, these combined dimensions are broadcast down into the individual event tables for app sessions, recordings, and subscriptions through a collision-safe merge. This enriched structure ensures that every action a user takes is heavily contextualized. The analytical approach then shifts from manual feature engineering to holistic feature discovery. The Python backend automatically scans these enriched event tables and feeds the entire user profile to the LLM simultaneously.

## Agentic Workflows

This application implements true agentic behavior rather than relying on hardcoded rule-based triggers.

**Automated Deep Dives (Task 2):** When any metric drops or spikes by more than a ten percent absolute variance, the pipeline triggers a deep-dive investigation. To protect the AI from falling into the percentage trap on small user cohorts, the Python backend pre-calculates both the Week-over-Week percentage change and the absolute unit volume change for every single category. The AI acts as a data analyst, scanning all triggered metrics simultaneously to uncover correlations. It is strictly prompted to identify the single most impactful driving dimension by isolating the category with the largest absolute volume change, completely eliminating mathematical hallucinations. The frontend then dynamically sorts this data to render a perfectly sequenced breakdown chart for the stakeholders.

**Iterative Self-Verification Loop (Task 3):** To prevent LLM hallucinations or mathematical inconsistencies, the agent features a two-phase ReAct-style reflection loop. In the first phase, a programmatic Python function independently recalculates all Week-over-Week percentages from the raw dataframes to establish absolute ground truth. In the second phase, this verified ground-truth data is passed alongside the drafted narrative to Claude. The LLM acts as an auditor, cross-referencing its own drafted numbers against the programmatic truth. If it detects a hallucinated number or a contradiction, it rewrites the narrative to correct the error before displaying the final report.

## Data Integrity & Anomaly Handling

During the Exploratory Data Analysis phase, several critical data integrity issues were identified and systematically resolved within the ETL pipeline.

**Test User Cascading Deletion:** Internal test users were identified via the is_employee_test boolean in the users table. Simply removing them from the users table would leave orphaned engagement data in downstream tables, artificially inflating WBR metrics. The pipeline utilizes a strict cascading filter. It isolates valid user IDs and dynamically enforces an inclusion mask across the devices, app sessions, recordings, and subscriptions tables. It cascades further using valid recording IDs to filter the transcriptions and summaries tables, ensuring entirely clean aggregations.

**App Version Formatting:** The app_version column in the sessions table follows an X.Y convention rather than standard semantic versioning. Version numbers are identifiers, not quantities you do arithmetic on, so treating them as text matches their true meaning. Allowing a library like Pandas to default-parse these versions as floats introduces the risk of truncation errors. To ensure total accuracy, the pipeline explicitly forces the app_version column to load as string text. This guarantees that cohorting and string-matching during the deep-dive analysis execute flawlessly.

**The NA Region Parsing Bug:** Users from the United States and Canada are categorized under the NA region. By default, standard CSV parsers interpret the string "NA" as a missing null value, effectively deleting the regional data for the company's largest market. The default parser was overridden in the pipeline to explicitly preserve North American data.

**Heterogeneous Date Formats:** Unstructured date formats across seven different tables caused standard datetime parsers to hang indefinitely. A mixed-format coercion strategy was enforced across all temporal columns, instantly bypassing the bottleneck and forcing rapid parsing.

## How to Run the Application

**Environment Setup:** You should create a Python virtual environment to prevent dependency conflicts. Once activated, use the package manager to install the required libraries listed in the requirements document.

**Configure OpenRouter API:** Create an environment variable file in the root directory and assign your OpenRouter API key to the OPENROUTER_API_KEY variable. The system includes robust error handling, so if the key is missing or invalid, the pipeline will simply bypass the LLM, log the specific API error to the UI, and output unverified math to prevent the application from crashing.

**Launch the Server:** Start the Flask backend by running the main application script via Python. Once the local web server initializes, open your browser and navigate to the localhost port. Select a date from the dynamically generated dropdown and run the analysis.