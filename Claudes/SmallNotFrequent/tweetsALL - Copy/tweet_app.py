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
from migrate_pmc_venkatesh_flora_water import (
    CATEGORY as PMC_WATER_CATEGORY,
    BASE_TWEET as PMC_WATER_TWEET,
    DAILY_HANDLE as PMC_WATER_HANDLE,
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

from tweet_paths import DB_PATH

DEFAULT_TWEET_TEMPLATES = [
    {
        "category": PMC_SHRUBS_CATEGORY,
        "tweet_text": PMC_SHRUBS_TWEET,
        "daily_handle": PMC_SHRUBS_HANDLE,
    },
    {
        "category": PMC_WATER_CATEGORY,
        "tweet_text": PMC_WATER_TWEET,
        "daily_handle": PMC_WATER_HANDLE,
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
        
    query = f"CREATE TABLE IF NOT EXISTS tweets ({', '.join(columns)})"
    cursor.execute(query)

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
    conn.commit()
    conn.close()

def get_all_categories():
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute("SELECT category FROM tweets")
    cats = [row[0] for row in cursor.fetchall()]
    conn.close()
    return cats

def get_tweet(category):
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM tweets WHERE category=?", (category,))
    row = cursor.fetchone()
    conn.close()
    
    if not row:
        return None
    
    # row is a tuple, let's map it to a dict based on schema
    keys = ["id", "category", "tweet_text", "daily_handle"] + [f"day_{i}" for i in range(1, 32)]
    return dict(zip(keys, row))

def save_tweet(category, tweet_text, daily_handle, bulk_handles_text):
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
        update_query = "UPDATE tweets SET tweet_text=?, daily_handle=?"
        params = [tweet_text, daily_handle]
        for i in range(1, 32):
            update_query += f", day_{i}=?"
            params.append(days[i-1])
        update_query += " WHERE category=?"
        params.append(category)
        cursor.execute(update_query, tuple(params))
    else:
        insert_query = "INSERT INTO tweets (category, tweet_text, daily_handle"
        for i in range(1, 32):
            insert_query += f", day_{i}"
        insert_query += ") VALUES (?, ?, ?"
        for i in range(1, 32):
            insert_query += ", ?"
        insert_query += ")"
        
        params = [category, tweet_text, daily_handle] + days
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
    cursor.execute("SELECT handle, last_retweeted_url FROM retweet_handles")
    handles = cursor.fetchall()
    conn.close()
    return handles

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

mode = st.sidebar.radio("Navigation", ["Manage Tweets", "Post Tweets", "Manage Retweets"])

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
            category = st.text_input("Category Name", value=current_data["category"] if current_data else category_to_edit)
            tweet_text = st.text_area("Base Tweet Message", value=current_data["tweet_text"] if current_data else "", height=150)
            daily_handle = st.text_input("Daily Handle (Repeating, e.g. @PMCPune)", value=current_data["daily_handle"] if current_data else "")
            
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
                
            bulk_handles = st.text_area("Bulk Handles (One set per line, for days 1-31)", value=bulk_text, height=300, help="Line 1 will be used on the 1st of the month, Line 2 on the 2nd, etc. You can put multiple handles per line like '@a @b'.")
            
            col1, col2 = st.columns([1, 5])
            with col1:
                submitted = st.form_submit_button("Save Template", type="primary")
            
        if submitted:
            if not category.strip():
                st.error("Category name is required.")
            elif not tweet_text.strip():
                st.error("Base tweet message is required.")
            else:
                save_tweet(category.strip(), tweet_text.strip(), daily_handle.strip(), bulk_handles)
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
    if not categories:
        st.info("No tweet templates available. Please create them in 'Manage Tweets' first.")
    else:
        st.write("Select the categories you want to post tweets for right now. The system will use today's date to determine which rotating handles to use.")
        
        # Checkboxes
        selected_cats = []
        
        # "Select All" option
        select_all = st.checkbox("Select All")
        
        for cat in categories:
            if st.checkbox(cat, value=select_all):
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
                        success, log_msg = post_tweet_for_category(cat)
                        logs.append(log_msg)
                        log_output.markdown("\n\n".join(logs))
                        
                        if success:
                            st.success(f"Successfully posted for {cat}!")
                        else:
                            st.error(f"Failed to post for {cat}. See logs.")
                    except Exception as e:
                        logs.append(f"❌ Critical error for {cat}: {str(e)}")
                        log_output.markdown("\n\n".join(logs))
                        st.error(f"Error posting for {cat}: {e}")
                        
                    progress_bar.progress((idx + 1) / len(selected_cats))
                    
                status_text.text("Finished processing all selected categories.")
                st.balloons()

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
            for h, last_url in handles:
                with st.container():
                    c1, c2, c3 = st.columns([2, 3, 1])
                    c1.write(f"**{h}**")
                    if last_url:
                        c2.write(f"[Last Tweet]({last_url})")
                    else:
                        c2.write("Not yet retweeted")
                    if c3.button("Remove", key=f"del_{h}"):
                        delete_retweet_handle(h)
                        st.rerun()
                st.divider()
