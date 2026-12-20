import streamlit as st
import sqlite3
import os
import subprocess
import datetime
from post_tweet import post_tweet_for_category, LOGS_DIR, SCREENSHOTS_DIR
from migrate_pmc_hadapsar_mundhwa_shrubs import (
    CATEGORY as PMC_SHRUBS_CATEGORY,
    BASE_TWEET as PMC_SHRUBS_TWEET,
    DAILY_HANDLE as PMC_SHRUBS_HANDLE,
)
from migrate_apple_samsung_charger import (
    CATEGORY as APPLE_SAMSUNG_CATEGORY,
    BASE_TWEET as APPLE_SAMSUNG_TWEET,
    DAILY_HANDLE as APPLE_SAMSUNG_HANDLE,
)
from migrate_gadkari_ethanol import (
    CATEGORY as GADKARI_ETHANOL_CATEGORY,
    BASE_TWEET as GADKARI_ETHANOL_TWEET,
    DAILY_HANDLE as GADKARI_ETHANOL_HANDLE,
)
from migrate_pmc_roads import (
    CATEGORY as PMC_ROADS_CATEGORY,
    BASE_TWEET as PMC_ROADS_TWEET,
    DAILY_HANDLE as PMC_ROADS_HANDLE,
)
from migrate_pmc_roads_jadhav_nagar import (
    CATEGORY as PMC_JADHAV_NAGAR_CATEGORY,
    BASE_TWEET as PMC_JADHAV_NAGAR_TWEET,
    DAILY_HANDLE as PMC_JADHAV_NAGAR_HANDLE,
)
from migrate_pmc_complaint_closure import (
    CATEGORY as PMC_COMPLAINT_CLOSURE_CATEGORY,
    BASE_TWEET as PMC_COMPLAINT_CLOSURE_TWEET,
    DAILY_HANDLE as PMC_COMPLAINT_CLOSURE_HANDLE,
)
from migrate_mseb_outages import (
    CATEGORY as MSEB_OUTAGES_CATEGORY,
    BASE_TWEET as MSEB_OUTAGES_TWEET,
    DAILY_HANDLE as MSEB_OUTAGES_HANDLE,
)
from migrate_rock_blasting_mundhwa import (
    CATEGORY as MUNDHWA_BLASTING_CATEGORY,
    BASE_TWEET as MUNDHWA_BLASTING_TWEET,
    DAILY_HANDLE as MUNDHWA_BLASTING_HANDLE,
)

from tweet_paths import DB_PATH

DEFAULT_TWEET_TEMPLATES = [
    {
        "category": PMC_SHRUBS_CATEGORY,
        "tweet_text": PMC_SHRUBS_TWEET,
        "daily_handle": PMC_SHRUBS_HANDLE,
    },
    {
        "category": APPLE_SAMSUNG_CATEGORY,
        "tweet_text": APPLE_SAMSUNG_TWEET,
        "daily_handle": APPLE_SAMSUNG_HANDLE,
    },
    {
        "category": GADKARI_ETHANOL_CATEGORY,
        "tweet_text": GADKARI_ETHANOL_TWEET,
        "daily_handle": GADKARI_ETHANOL_HANDLE,
    },
    {
        "category": PMC_ROADS_CATEGORY,
        "tweet_text": PMC_ROADS_TWEET,
        "daily_handle": PMC_ROADS_HANDLE,
    },
    {
        "category": PMC_JADHAV_NAGAR_CATEGORY,
        "tweet_text": PMC_JADHAV_NAGAR_TWEET,
        "daily_handle": PMC_JADHAV_NAGAR_HANDLE,
    },
    {
        "category": PMC_COMPLAINT_CLOSURE_CATEGORY,
        "tweet_text": PMC_COMPLAINT_CLOSURE_TWEET,
        "daily_handle": PMC_COMPLAINT_CLOSURE_HANDLE,
    },
    {
        "category": MSEB_OUTAGES_CATEGORY,
        "tweet_text": MSEB_OUTAGES_TWEET,
        "daily_handle": MSEB_OUTAGES_HANDLE,
    },
    {
        "category": MUNDHWA_BLASTING_CATEGORY,
        "tweet_text": MUNDHWA_BLASTING_TWEET,
        "daily_handle": MUNDHWA_BLASTING_HANDLE,
    },
]

def init_db():
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    
    # Create table if not exists
    # We will dynamically create day_1 to day_31 columns
    columns = ["id INTEGER PRIMARY KEY AUTOINCREMENT", 
               "category TEXT UNIQUE", 
               "tweet_text TEXT", 
               "daily_handle TEXT"]
    for i in range(1, 32):
        columns.append(f"day_{i} TEXT")
    columns.append("list_name TEXT")
        
    query = f"CREATE TABLE IF NOT EXISTS tweets ({', '.join(columns)})"
    cursor.execute(query)
    
    try:
        cursor.execute("ALTER TABLE tweets ADD COLUMN list_name TEXT")
    except sqlite3.OperationalError:
        pass

    # Seed default templates once; INSERT OR IGNORE keeps existing user-edited rows intact.
    for template in DEFAULT_TWEET_TEMPLATES:
        cursor.execute(
            "INSERT OR IGNORE INTO tweets (category, tweet_text, daily_handle) VALUES (?, ?, ?)",
            (template["category"], template["tweet_text"], template["daily_handle"])
        )
    
    cursor.execute('''CREATE TABLE IF NOT EXISTS retweet_handles (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        handle TEXT UNIQUE,
                        last_retweeted_url TEXT
                    )''')
                    
    cursor.execute('''CREATE TABLE IF NOT EXISTS tweet_lists (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        name TEXT UNIQUE
                    )''')
    conn.commit()
    conn.close()

def get_all_categories():
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute("SELECT category FROM tweets")
    cats = [row[0] for row in cursor.fetchall()]
    conn.close()
    return cats

def get_all_categories_with_details():
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute("SELECT category, tweet_text, list_name FROM tweets")
    rows = cursor.fetchall()
    conn.close()
    return {row[0]: {"tweet_text": row[1], "list_name": row[2] if row[2] else ""} for row in rows}

def get_all_defined_lists():
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute("SELECT name FROM tweet_lists")
    lists = [row[0] for row in cursor.fetchall()]
    conn.close()
    return lists

def save_list(name):
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute("INSERT OR IGNORE INTO tweet_lists (name) VALUES (?)", (name.strip(),))
    conn.commit()
    conn.close()

def delete_list(name):
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute("DELETE FROM tweet_lists WHERE name=?", (name,))
    conn.commit()
    conn.close()

def get_all_lists():
    defined = set(get_all_defined_lists())
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute("SELECT DISTINCT list_name FROM tweets WHERE list_name IS NOT NULL AND list_name != ''")
    for row in cursor.fetchall():
        for l in row[0].split(','):
            if l.strip():
                defined.add(l.strip())
    conn.close()
    return sorted(list(defined))

def get_tweet(category):
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM tweets WHERE category=?", (category,))
    row = cursor.fetchone()
    conn.close()
    
    if not row:
        return None
    
    # row is a tuple, let's map it to a dict based on schema
    keys = ["id", "category", "tweet_text", "daily_handle"] + [f"day_{i}" for i in range(1, 32)] + ["list_name"]
    return dict(zip(keys, row))

def save_tweet(category, tweet_text, daily_handle, bulk_handles_text, list_name):
    handles_list = [h.strip() for h in bulk_handles_text.split('\n')]
    
    # Pad or truncate to 31 elements
    days = []
    for i in range(31):
        if i < len(handles_list) and handles_list[i]:
            days.append(handles_list[i])
        else:
            days.append("")
            
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    
    # Check if exists
    cursor.execute("SELECT id FROM tweets WHERE category=?", (category,))
    exists = cursor.fetchone()
    
    if exists:
        update_query = "UPDATE tweets SET tweet_text=?, daily_handle=?, list_name=?"
        params = [tweet_text, daily_handle, list_name]
        for i in range(1, 32):
            update_query += f", day_{i}=?"
            params.append(days[i-1])
        update_query += " WHERE category=?"
        params.append(category)
        cursor.execute(update_query, tuple(params))
    else:
        insert_query = "INSERT INTO tweets (category, tweet_text, daily_handle, list_name"
        for i in range(1, 32):
            insert_query += f", day_{i}"
        insert_query += ") VALUES (?, ?, ?, ?"
        for i in range(1, 32):
            insert_query += ", ?"
        insert_query += ")"
        
        params = [category, tweet_text, daily_handle, list_name] + days
        cursor.execute(insert_query, tuple(params))
        
    conn.commit()
    conn.close()

def delete_tweet(category):
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute("DELETE FROM tweets WHERE category=?", (category,))
    conn.commit()
    conn.close()

def get_retweet_handles():
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute("SELECT handle, last_retweeted_url, COALESCE(is_low_frequency, 0), COALESCE(consecutive_empty_runs, 0), COALESCE(total_runs_checked, 0), COALESCE(total_tweets_found, 0), last_checked_at, COALESCE(consecutive_tweets_found, 0) FROM retweet_handles ORDER BY is_low_frequency ASC, handle ASC")
    handles = cursor.fetchall()
    conn.close()
    return handles

def reset_handle_frequency(handle):
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute("UPDATE retweet_handles SET is_low_frequency = 0, consecutive_empty_runs = 0, consecutive_tweets_found = 0 WHERE handle = ?", (handle,))
    conn.commit()
    conn.close()

def save_retweet_handle(handle_input):
    handle_input = handle_input.strip()
    
    # Extract handle if it's a full URL
    if "x.com/" in handle_input:
        handle = handle_input.split("x.com/")[-1].split("/")[0].split("?")[0]
    elif "twitter.com/" in handle_input:
        handle = handle_input.split("twitter.com/")[-1].split("/")[0].split("?")[0]
    else:
        handle = handle_input
        
    if not handle.startswith("@"):
        handle = "@" + handle
        
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute("INSERT OR IGNORE INTO retweet_handles (handle, last_retweeted_url) VALUES (?, ?)", (handle, ""))
    conn.commit()
    conn.close()

def delete_retweet_handle(handle):
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute("DELETE FROM retweet_handles WHERE handle=?", (handle,))
    conn.commit()
    conn.close()

st.set_page_config(page_title="Tweet Manager", layout="wide")

init_db()

st.title("🐦 Central Tweet Manager")

mode = st.sidebar.radio("Navigation", ["Manage Tweets", "Post Tweets", "Manage Lists", "Manage Retweets"])

if mode == "Manage Tweets":
    st.header("Manage Tweet Templates")
    
    categories = get_all_categories()
    selected_action = st.radio("Action", ["Create New", "Edit Existing"], horizontal=True)
    
    if selected_action == "Edit Existing" and not categories:
        st.warning("No categories found. Please create one.")
    else:
        category_to_edit = ""
        current_data = None
        
        if selected_action == "Edit Existing":
            category_to_edit = st.selectbox("Select Category", categories)
            current_data = get_tweet(category_to_edit)
            
        with st.form("tweet_form"):
            form_key_prefix = category_to_edit if selected_action == "Edit Existing" else "new"
            category = st.text_input("Category Name", value=current_data["category"] if current_data else category_to_edit, key=f"{form_key_prefix}_cat")
            
            all_lists_available = get_all_lists()
            current_lists = []
            if current_data and current_data.get("list_name"):
                current_lists = [l.strip() for l in current_data["list_name"].split(',') if l.strip()]
            
            # Make sure current_lists are in options
            for cl in current_lists:
                if cl not in all_lists_available:
                    all_lists_available.append(cl)
                    
            selected_lists = st.multiselect("Assign to List(s)", options=all_lists_available, default=current_lists, key=f"{form_key_prefix}_lists")
            list_name = ",".join(selected_lists)
            
            tweet_text = st.text_area("Base Tweet Message", value=current_data["tweet_text"] if current_data else "", height=150, key=f"{form_key_prefix}_text")
            daily_handle = st.text_input("Daily Handle (Repeating, e.g. @PMCPune)", value=current_data["daily_handle"] if current_data else "", key=f"{form_key_prefix}_handle")
            
            # Reconstruct bulk handles text
            bulk_text = ""
            if current_data:
                handles = []
                for i in range(1, 32):
                    h = current_data[f"day_{i}"]
                    handles.append(h if h else "")
                # Trim trailing empty lines
                while handles and handles[-1] == "":
                    handles.pop()
                bulk_text = "\n".join(handles)
                
            bulk_handles = st.text_area("Bulk Handles (One set per line, for days 1-31)", value=bulk_text, height=300, help="Line 1 will be used on the 1st of the month, Line 2 on the 2nd, etc. You can put multiple handles per line like '@a @b'.", key=f"{form_key_prefix}_bulk")
            
            col1, col2 = st.columns([1, 5])
            with col1:
                submitted = st.form_submit_button("Save Template", type="primary")
            
        if submitted:
            if not category.strip():
                st.error("Category name is required.")
            elif not tweet_text.strip():
                st.error("Base tweet message is required.")
            else:
                save_tweet(category.strip(), tweet_text.strip(), daily_handle.strip(), bulk_handles, list_name.strip())
                st.success(f"Successfully saved template for '{category.strip()}'!")
                st.rerun()
                
        if selected_action == "Edit Existing":
            if st.button("Delete this Category", type="primary", use_container_width=False):
                delete_tweet(category_to_edit)
                st.success(f"Deleted '{category_to_edit}'!")
                st.rerun()

elif mode == "Post Tweets":
    st.header("Post Tweets")
    st.caption(
        f"Each run also writes file logs under `{LOGS_DIR}` and PNG screenshots under `{SCREENSHOTS_DIR}`."
    )
    
    categories = get_all_categories()
    all_lists = get_all_lists()
    
    if not categories:
        st.info("No tweet templates available. Please create them in 'Manage Tweets' first.")
    else:
        st.write("Select the categories you want to post tweets for right now. The system will use today's date to determine which rotating handles to use.")
        
        selected_list = st.selectbox("Filter by List", ["All"] + all_lists)
        
        # Checkboxes
        selected_cats = []
        
        # "Select All" option
        select_all = st.checkbox("Select All")
        
        details = get_all_categories_with_details()
        for cat in categories:
            cat_details = details.get(cat, {"tweet_text": "", "list_name": ""})
            tweet_text = cat_details["tweet_text"]
            cat_lists = [l.strip() for l in cat_details["list_name"].split(",") if l.strip()]
            
            if selected_list != "All" and selected_list not in cat_lists:
                continue

            preview_text = tweet_text.replace('\n', ' ').strip()
            if len(preview_text) > 120:
                preview_text = preview_text[:117] + "..."
            label = f"{cat} — {preview_text}"
            if st.checkbox(label, value=select_all, help=tweet_text):
                selected_cats.append(cat)
                
        if st.button("🚀 Post Selected Tweets", type="primary"):
            if not selected_cats:
                st.warning("Please select at least one category to post.")
            else:
                st.write("### Posting Progress")
                progress_bar = st.progress(0)
                status_text = st.empty()
                
                log_output = st.empty()
                logs = []
                
                for idx, cat in enumerate(selected_cats):
                    status_text.text(f"Posting for '{cat}'... ({idx+1}/{len(selected_cats)})")
                    logs.append(f"**[{datetime.datetime.now().strftime('%H:%M:%S')}] Starting post for: {cat}**")
                    log_output.markdown("\n\n".join(logs))
                    
                    try:
                        # Call the imported function
                        success, log_msg, key_id = post_tweet_for_category(cat)
                        logs.append(log_msg)
                        log_output.markdown("\n\n".join(logs))
                        
                        if success:
                            st.success(f"Successfully posted for {cat}! (NVIDIA key: {key_id})")
                        else:
                            st.error(f"Failed to post for {cat}. See logs. (NVIDIA key tried: {key_id})")
                    except Exception as e:
                        logs.append(f"❌ Critical error for {cat}: {str(e)}")
                        log_output.markdown("\n\n".join(logs))
                        st.error(f"Error posting for {cat}: {e}")
                        
                    progress_bar.progress((idx + 1) / len(selected_cats))
                    
                status_text.text("Finished processing all selected categories.")
                st.balloons()
                
                st.info("Finished execution.")

elif mode == "Manage Retweets":
    st.header("Manage Retweets")
    st.caption(
        f"Retweet runs log to `{os.path.join(LOGS_DIR, 'retweet_engine.log')}` and error screenshots under `{SCREENSHOTS_DIR}`."
    )
    st.write("Add handles to monitor for new tweets to retweet automatically. The system will skip tweets that have already been retweeted.")
    
    col1, col2 = st.columns([1, 1])
    
    with col1:
        st.subheader("Add Handle")
        with st.form("retweet_form"):
            new_handle = st.text_input("Twitter Handle or Profile URL (e.g. @elonmusk or https://x.com/elonmusk)")
            submitted = st.form_submit_button("Add to Monitor List")
            if submitted:
                if new_handle:
                    save_retweet_handle(new_handle)
                    st.success(f"Added {new_handle}!")
                    st.rerun()
                else:
                    st.error("Please enter a handle.")
                    
        st.subheader("Run Retweet Engine")
        if st.button("🔄 Execute Retweets Now", type="primary"):
            st.info("Starting Retweet Engine...")
            try:
                from retweet_engine import run_all_retweets
                success, logs = run_all_retweets()
                if success:
                    st.success("Retweet engine completed successfully.")
                else:
                    st.error("Retweet engine finished with some errors.")
                st.text_area("Execution Logs", value="\n".join(logs), height=300)
            except Exception as e:
                st.error(f"Error starting retweet engine: {e}")
                    
    with col2:
        st.subheader("Currently Monitored Handles")
        handles = get_retweet_handles()
        if not handles:
            st.info("No handles are currently being monitored.")
        else:
            active_cnt = sum(1 for row in handles if row[2] == 0)
            low_freq_cnt = sum(1 for row in handles if row[2] == 1)
            
            st.caption(f"📊 **Summary:** {len(handles)} total | 🔥 {active_cnt} Active (Daily) | 💤 {low_freq_cnt} Low Frequency (Sunday Only)")
            
            for row in handles:
                h, last_url, is_low_freq, empty_runs, total_checked, total_found, last_checked, tweets_found_cnt = row[0], row[1], row[2], row[3], row[4], row[5], row[6], row[7]
                with st.container():
                    c1, c2, c3, c4 = st.columns([2, 2, 2, 1])
                    
                    if is_low_freq:
                        c1.markdown(f"**{h}** <br><span style='color:orange;font-size:12px;'>💤 Sunday Only (Low Freq)</span>", unsafe_allow_html=True)
                        status_str = f"Recovery: {tweets_found_cnt}/2 tweets"
                    else:
                        c1.markdown(f"**{h}** <br><span style='color:green;font-size:12px;'>🔥 Active Daily</span>", unsafe_allow_html=True)
                        status_str = f"Empty runs: {empty_runs}/5"
                        
                    if last_url:
                        c2.markdown(f"[Latest Tweet]({last_url})<br><small>{status_str}</small>", unsafe_allow_html=True)
                    else:
                        c2.markdown(f"Not yet retweeted<br><small>{status_str}</small>", unsafe_allow_html=True)
                        
                    if is_low_freq:
                        if c3.button("Reset Daily", key=f"reset_{h}"):
                            reset_handle_frequency(h)
                            st.rerun()
                    else:
                        c3.caption(f"Checked {total_checked}x")
                        
                    if c4.button("Remove", key=f"del_{h}"):
                        delete_retweet_handle(h)
                        st.rerun()
                st.divider()

elif mode == "Manage Lists":
    st.header("Manage Lists")
    st.write("Create lists so you can group your tweet templates and easily post them together.")
    
    col1, col2 = st.columns([1, 1])
    
    with col1:
        st.subheader("Create New List")
        with st.form("new_list_form"):
            new_list_name = st.text_input("List Name")
            submitted = st.form_submit_button("Create List")
            if submitted:
                if new_list_name.strip():
                    save_list(new_list_name)
                    st.success(f"List '{new_list_name}' created!")
                    st.rerun()
                else:
                    st.error("Please enter a valid list name.")
                    
    with col2:
        st.subheader("Existing Lists")
        defined_lists = get_all_defined_lists()
        if not defined_lists:
            st.info("No lists created yet.")
        else:
            for lname in defined_lists:
                with st.container():
                    c1, c2 = st.columns([4, 1])
                    c1.write(f"**{lname}**")
                    if c2.button("Delete", key=f"del_list_{lname}"):
                        delete_list(lname)
                        st.rerun()
                st.divider()
                
    st.divider()
    st.subheader("Assign Tweets to Lists")
    if not defined_lists:
        st.info("Please create a list first before assigning tweets.")
    else:
        list_to_assign = st.selectbox("Select List to Manage", defined_lists)
        categories_details = get_all_categories_with_details()
        categories = list(categories_details.keys())
        
        if not categories:
            st.info("No tweets found. Please create tweet templates first.")
        else:
            st.write(f"Select the tweets you want to include in the **{list_to_assign}** list:")
            with st.form("assign_list_form"):
                tweet_selections = {}
                for cat in categories:
                    cat_lists = [l.strip() for l in categories_details[cat]["list_name"].split(',') if l.strip()]
                    is_in_list = list_to_assign in cat_lists
                    tweet_selections[cat] = st.checkbox(cat, value=is_in_list, key=f"assign_{list_to_assign}_{cat}")
                    
                submitted_assign = st.form_submit_button("Save Assignments", type="primary")
                if submitted_assign:
                    conn = sqlite3.connect(DB_PATH)
                    cursor = conn.cursor()
                    for cat, selected in tweet_selections.items():
                        cat_lists = [l.strip() for l in categories_details[cat]["list_name"].split(',') if l.strip()]
                        
                        changed = False
                        if selected and list_to_assign not in cat_lists:
                            cat_lists.append(list_to_assign)
                            changed = True
                        elif not selected and list_to_assign in cat_lists:
                            cat_lists.remove(list_to_assign)
                            changed = True
                            
                        if changed:
                            new_list_name = ",".join(cat_lists)
                            cursor.execute("UPDATE tweets SET list_name=? WHERE category=?", (new_list_name, cat))
                    conn.commit()
                    conn.close()
                    st.success(f"Assignments saved for '{list_to_assign}'!")
                    st.rerun()
