import pandas as pd
import os

def run_wbr_pipeline(data_dir, wbr_start, wbr_end, prev_start, prev_end):
    
    # Load all required tables
    files = ["users.csv", "devices.csv", "app_sessions.csv", "recordings.csv", "subscriptions.csv", "transcriptions.csv", "summaries.csv"]
    raw_data = {}
    for file in files:
        path = os.path.join(data_dir, file)
        if file == 'users.csv':
            raw_data['users'] = pd.read_csv(path, keep_default_na=False, na_values=[''])
        elif file == 'app_sessions.csv':
            raw_data['app_sessions'] = pd.read_csv(path, dtype={'app_version': str})
        else:
            raw_data[file.split('.')[0]] = pd.read_csv(path)

    # Clean & Filter Test Users
    users_df = raw_data['users'].copy()
    valid_users = users_df[users_df['is_employee_test'] == False].copy()
    valid_users['signup_at'] = pd.to_datetime(valid_users['signup_at'], errors='coerce', format='mixed')
    valid_ids = valid_users['user_id'].unique()

    # Cascade filter to primary tables
    clean = {'users': valid_users}
    for table in ['devices', 'app_sessions', 'recordings', 'subscriptions']:
        df = raw_data[table][raw_data[table]['user_id'].isin(valid_ids)].copy()
        for col in df.columns:
            if 'at' in col:
                df[col] = pd.to_datetime(df[col], errors='coerce', format='mixed')
        clean[table] = df
        
    # Cascade filter to secondary tables using valid recording IDs
    valid_recordings = clean['recordings']['recording_id'].unique()
    for table in ['transcriptions', 'summaries']:
        clean[table] = raw_data[table][raw_data[table]['recording_id'].isin(valid_recordings)].copy()

    # Build Unified User Profiles (Enriched Dimension Table)
    user_dims = clean['users'][['user_id', 'region', 'acquisition_channel']]
    
    # Extract Latest States
    device_dims = clean['devices'].sort_values('paired_at', ascending=False).drop_duplicates(subset=['user_id'], keep='first')[['user_id', 'device_model']]
    session_dims = clean['app_sessions'].sort_values('session_start_at', ascending=False).drop_duplicates(subset=['user_id'], keep='first')[['user_id', 'os', 'app_version']]
    sub_dims = clean['subscriptions'].sort_values('started_at', ascending=False).drop_duplicates(subset=['user_id'], keep='first')[['user_id', 'plan']]
    
    # Extract Most Frequent Categorical States (Mode)
    def get_mode(x):
        m = x.mode()
        return m.iloc[0] if not m.empty else None

    lang_dims = clean['recordings'].groupby('user_id')['language'].agg(get_mode).reset_index()
    
    trans_with_user = pd.merge(clean['transcriptions'], clean['recordings'][['recording_id', 'user_id']], on='recording_id', how='left')
    trans_dims = trans_with_user.groupby('user_id')['transcript_provider'].agg(get_mode).reset_index()
    
    sum_with_user = pd.merge(clean['summaries'], clean['recordings'][['recording_id', 'user_id']], on='recording_id', how='left')
    sum_dims = sum_with_user.groupby('user_id')['summary_type'].agg(get_mode).reset_index()

    # Merge into a single master profile
    user_profiles = user_dims.merge(device_dims, on='user_id', how='left') \
                             .merge(session_dims, on='user_id', how='left') \
                             .merge(sub_dims, on='user_id', how='left') \
                             .merge(lang_dims, on='user_id', how='left') \
                             .merge(trans_dims, on='user_id', how='left') \
                             .merge(sum_dims, on='user_id', how='left')

    # Collision-safe profile broadcasting
    def merge_profile(fact_df, profile_df):
        cols_to_add = [c for c in profile_df.columns if c not in fact_df.columns or c == 'user_id']
        return pd.merge(fact_df, profile_df[cols_to_add], on='user_id', how='left')

    sessions_joined = merge_profile(clean['app_sessions'], user_profiles)
    recordings_joined = merge_profile(clean['recordings'], user_profiles)
    subs_joined = merge_profile(clean['subscriptions'], user_profiles)

    # Calculate Metrics dynamically
    def calc_period(start, end):
        return {
            "Signups": valid_users[valid_users['signup_at'].between(start, end)].shape[0],
            "Sessions": sessions_joined[sessions_joined['session_start_at'].between(start, end)].shape[0],
            "Recordings": recordings_joined[recordings_joined['created_at'].between(start, end)].shape[0],
            "Subscriptions": subs_joined[subs_joined['started_at'].between(start, end)].shape[0]
        }

    current_metrics = calc_period(wbr_start, wbr_end)
    prev_metrics = calc_period(prev_start, prev_end)

    metrics_summary = {}
    for key in current_metrics:
        curr, prev = current_metrics[key], prev_metrics[key]
        wow = ((curr - prev) / prev * 100) if prev > 0 else 0
        metrics_summary[key] = {"current": curr, "prev": prev, "wow": wow}

    return {
        "metrics": metrics_summary,
        "dataframes": {
            "users": valid_users, "sessions": sessions_joined, 
            "recordings": recordings_joined, "subscriptions": subs_joined
        },
        "dates": {
            "curr_start": wbr_start, "curr_end": wbr_end, 
            "prev_start": prev_start, "prev_end": prev_end
        }
    }