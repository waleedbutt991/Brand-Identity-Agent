import streamlit as st
import os
import requests
import json
import time
import hashlib
import uuid
from datetime import datetime
import bcrypt
import sqlite3
import pickle

# --- Page Setup ---
st.set_page_config(
    page_title="AI Creative Brand Suite", 
    page_icon="🎨", 
    layout="wide",
    initial_sidebar_state="expanded"
)

# --- SQLite Database Setup ---
def init_database():
    """Initialize SQLite database for permanent storage"""
    conn = sqlite3.connect('brand_suite.db', check_same_thread=False)
    c = conn.cursor()
    
    # Users table
    c.execute('''
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            email TEXT,
            password_hash TEXT NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            last_login TIMESTAMP
        )
    ''')
    
    # Brands table (stores brand conversations)
    c.execute('''
        CREATE TABLE IF NOT EXISTS brands (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER,
            brand_name TEXT NOT NULL,
            conversation_id TEXT UNIQUE,
            brand_data BLOB,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            updated_at TIMESTAMP,
            FOREIGN KEY (user_id) REFERENCES users (id)
        )
    ''')
    
    # Create index for faster queries
    c.execute('CREATE INDEX IF NOT EXISTS idx_user_id ON brands(user_id)')
    c.execute('CREATE INDEX IF NOT EXISTS idx_username ON users(username)')
    
    conn.commit()
    conn.close()

# Initialize database on startup
init_database()

# --- Database Functions ---
def create_user_db(username, password, email=""):
    """Create new user in database"""
    conn = sqlite3.connect('brand_suite.db', check_same_thread=False)
    c = conn.cursor()
    
    # Check if user exists
    c.execute("SELECT id FROM users WHERE username = ?", (username,))
    if c.fetchone():
        conn.close()
        return False, "Username already exists"
    
    # Hash password
    hashed_pw = hash_password(password)
    
    # Insert user
    c.execute('''
        INSERT INTO users (username, email, password_hash, last_login)
        VALUES (?, ?, ?, ?)
    ''', (username, email, hashed_pw, datetime.now().isoformat()))
    
    conn.commit()
    user_id = c.lastrowid
    conn.close()
    
    return True, user_id

def login_user_db(username, password):
    """Login user from database"""
    conn = sqlite3.connect('brand_suite.db', check_same_thread=False)
    c = conn.cursor()
    
    # Get user
    c.execute('''
        SELECT id, username, password_hash FROM users 
        WHERE username = ?
    ''', (username,))
    
    user = c.fetchone()
    
    if not user:
        conn.close()
        return False, "User not found"
    
    user_id, username, stored_hash = user
    
    # Verify password
    if verify_password(stored_hash, password):
        # Update last login
        c.execute('''
            UPDATE users SET last_login = ? 
            WHERE id = ?
        ''', (datetime.now().isoformat(), user_id))
        
        conn.commit()
        
        # Load user's brands
        brands = load_user_brands(user_id)
        
        conn.close()
        
        # Set session state
        st.session_state.logged_in = True
        st.session_state.username = username
        st.session_state.user_id = user_id
        st.session_state.user_db_id = user_id
        st.session_state.all_brands = brands
        
        return True, "Login successful"
    else:
        conn.close()
        return False, "Invalid password"

def save_brand_to_db(user_id, brand_data):
    """Save brand to database"""
    if not user_id or not brand_data:
        return False
    
    conn = sqlite3.connect('brand_suite.db', check_same_thread=False)
    c = conn.cursor()
    
    try:
        # Serialize brand data
        serialized_data = pickle.dumps(brand_data)
        
        # Check if brand exists
        c.execute('''
            SELECT id FROM brands 
            WHERE user_id = ? AND conversation_id = ?
        ''', (user_id, brand_data.get('conversation_id', '')))
        
        existing = c.fetchone()
        
        brand_name = brand_data.get('name', 'Unnamed')[:100]  # Limit length
        conversation_id = brand_data.get('conversation_id', '')
        
        if existing:
            # Update existing brand
            c.execute('''
                UPDATE brands 
                SET brand_name = ?, brand_data = ?, updated_at = ?
                WHERE id = ?
            ''', (
                brand_name,
                serialized_data,
                datetime.now().isoformat(),
                existing[0]
            ))
        else:
            # Insert new brand
            c.execute('''
                INSERT INTO brands (user_id, brand_name, conversation_id, brand_data, updated_at)
                VALUES (?, ?, ?, ?, ?)
            ''', (
                user_id,
                brand_name,
                conversation_id,
                serialized_data,
                datetime.now().isoformat()
            ))
        
        conn.commit()
        return True
    except Exception as e:
        st.error(f"Database save error: {e}")
        return False
    finally:
        conn.close()

def load_user_brands(user_id):
    """Load all brands for a user"""
    if not user_id:
        return []
    
    conn = sqlite3.connect('brand_suite.db', check_same_thread=False)
    c = conn.cursor()
    
    try:
        c.execute('''
            SELECT brand_data FROM brands 
            WHERE user_id = ? 
            ORDER BY updated_at DESC
        ''', (user_id,))
        
        brands = []
        for row in c.fetchall():
            try:
                brand_data = pickle.loads(row[0])
                brands.append(brand_data)
            except:
                continue
        
        return brands
    except Exception as e:
        st.error(f"Database load error: {e}")
        return []
    finally:
        conn.close()

def delete_brand_from_db(user_id, conversation_id):
    """Delete a brand from database"""
    conn = sqlite3.connect('brand_suite.db', check_same_thread=False)
    c = conn.cursor()
    
    try:
        c.execute('''
            DELETE FROM brands 
            WHERE user_id = ? AND conversation_id = ?
        ''', (user_id, conversation_id))
        
        conn.commit()
        return True
    except:
        return False
    finally:
        conn.close()

# --- Password Hashing Functions ---
def hash_password(password):
    """Hash a password for storing"""
    salt = bcrypt.gensalt()
    hashed = bcrypt.hashpw(password.encode(), salt)
    return hashed.decode()

def verify_password(stored_password, provided_password):
    """Verify a stored password against a provided one"""
    try:
        return bcrypt.checkpw(provided_password.encode(), stored_password.encode())
    except:
        return False

# --- Load API Key ---
def load_api_key():
    """Try multiple ways to load API key"""
    api_key = None
    
    try:
        if hasattr(st, 'secrets'):
            api_key = st.secrets.get("OPENROUTER_API_KEY")
            if api_key:
                return api_key
    except:
        pass
    
    api_key = os.environ.get("OPENROUTER_API_KEY")
    if api_key:
        return api_key
    
    try:
        from dotenv import load_dotenv
        load_dotenv()
        api_key = os.environ.get("OPENROUTER_API_KEY")
        return api_key
    except:
        return None

OPENROUTER_API_KEY = load_api_key()

# --- Initialize Session State ---
def init_session_state():
    """Initialize all session state variables"""
    defaults = {
        # Authentication
        "logged_in": False,
        "username": "",
        "user_id": "",
        "user_db_id": None,
        
        # Brand Management
        "current_brand": {
            "name": "", 
            "copy": "", 
            "niche": "",
            "description": "",
            "timestamp": "",
            "conversation_id": str(uuid.uuid4())[:8],
            "history": [],
            "generation_options": {
                "style": "professional",
                "tone": "persuasive",
                "length": "medium",
                "include_offer": True,
                "include_contact": True
            }
        },
        
        # Multiple Options
        "current_options": [],
        "selected_option_index": 0,
        
        # Global History (loaded from DB)
        "all_brands": [],
        "session_id": str(uuid.uuid4())[:8],
        
        # Auto-save tracking
        "last_save": time.time()
    }
    
    for key, value in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = value

init_session_state()

# --- Core Functions ---
def create_sample_content(brand_name, niche, style="professional", tone="persuasive"):
    """Create sample content"""
    return f"""
# 🚀 **{brand_name if brand_name else 'Your Brand'}**

## ✨ **Why Choose Us?**

### ✅ **Premium Quality**
Experience excellence with our top-tier solutions.

### ✅ **24/7 Support**
Round-the-clock assistance for all your needs.

### ✅ **Innovative Approach**
Cutting-edge solutions for modern challenges.

## 📞 **Contact Us:**
📧 Email: contact@{brand_name.lower().replace(' ', '') if brand_name else 'yourbrand'}.com
📞 Phone: +1 (555) 123-4567

---
*Creating value since {datetime.now().year}*
"""

def generate_multiple_options(prompt, num_options=3):
    """Generate multiple creative options"""
    if not OPENROUTER_API_KEY:
        options = []
        for i in range(num_options):
            options.append(f"""
## Option {i+1}

### 🎯 **Unique Value Proposition**

This option focuses on innovative solutions and customer satisfaction.

### ✨ **Key Benefits:**

• Benefit 1: Exceptional quality
• Benefit 2: Reliable service  
• Benefit 3: Competitive pricing
• Benefit 4: Quick delivery

### 📞 **Get Started Today!**

Contact us for a free consultation.

---
*Option {i+1} - Creative Variation*
""")
        return options
    
    url = "https://openrouter.ai/api/v1/chat/completions"
    headers = {
        "Authorization": f"Bearer {OPENROUTER_API_KEY}",
        "Content-Type": "application/json"
    }
    
    enhanced_prompt = f"""{prompt}

Generate {num_options} COMPLETELY DIFFERENT creative variations.
Each variation should be unique in structure and content."""

    data = {
        "model": "meta-llama/llama-3.3-70b-instruct:free",
        "messages": [{"role": "user", "content": enhanced_prompt}],
        "max_tokens": 2000,
        "temperature": 0.8
    }
    
    try:
        with st.spinner(f"🤖 Generating {num_options} creative options..."):
            response = requests.post(url, headers=headers, json=data, timeout=60)
            
            if response.status_code == 200:
                content = response.json()['choices'][0]['message']['content']
                
                # Parse options
                options = []
                lines = content.split('\n')
                current_option = ""
                
                for line in lines:
                    if line.strip().startswith('Option') and ':' in line:
                        if current_option:
                            options.append(current_option.strip())
                        current_option = line + '\n'
                    elif current_option:
                        current_option += line + '\n'
                
                if current_option:
                    options.append(current_option.strip())
                
                if len(options) < num_options:
                    # Split into equal parts if parsing failed
                    import textwrap
                    parts = textwrap.wrap(content, width=len(content)//num_options)
                    options = [f"## Option {i+1}\n\n{part}" for i, part in enumerate(parts[:num_options])]
                
                return options[:num_options]
            else:
                return [create_sample_content("", "", "professional", "persuasive")] * num_options
                
    except Exception as e:
        return [create_sample_content("", "", style, tone) for style in ["professional", "creative", "casual"]][:num_options]

# --- Authentication UI ---
def show_auth_ui():
    """Show login/signup interface"""
    col1, col2, col3 = st.columns([1, 2, 1])
    
    with col2:
        st.title("🔐 AI Brand Suite")
        
        tab1, tab2 = st.tabs(["Login", "Sign Up"])
        
        with tab1:
            st.subheader("Existing User")
            login_username = st.text_input("Username", key="login_username")
            login_password = st.text_input("Password", type="password", key="login_password")
            
            if st.button("Login", use_container_width=True, type="primary"):
                if login_username and login_password:
                    success, message = login_user_db(login_username, login_password)
                    if success:
                        st.success(f"Welcome back, {login_username}!")
                        time.sleep(1)
                        st.rerun()
                    else:
                        st.error(message)
                else:
                    st.error("Please enter username and password")
        
        with tab2:
            st.subheader("New User")
            signup_username = st.text_input("Choose Username", key="signup_username")
            signup_email = st.text_input("Email (optional)", key="signup_email")
            signup_password = st.text_input("Choose Password", type="password", key="signup_password")
            signup_confirm = st.text_input("Confirm Password", type="password", key="signup_confirm")
            
            if st.button("Create Account", use_container_width=True):
                if not signup_username or not signup_password:
                    st.error("Username and password are required")
                elif signup_password != signup_confirm:
                    st.error("Passwords do not match")
                elif len(signup_password) < 6:
                    st.error("Password must be at least 6 characters")
                else:
                    success, message = create_user_db(signup_username, signup_password, signup_email)
                    if success:
                        st.success("Account created! Please login.")
                    else:
                        st.error(message)

# --- Sidebar with Brand History ---
def sidebar():
    """Create sidebar with user info and brand history"""
    with st.sidebar:
        st.title("📚 Brand Studio")
        
        if st.session_state.logged_in:
            st.success(f"👤 {st.session_state.username}")
            
            col_logout, col_new = st.columns(2)
            with col_logout:
                if st.button("🚪 Logout", use_container_width=True):
                    logout_user()
            with col_new:
                if st.button("🆕 New Brand", use_container_width=True, type="primary"):
                    st.session_state.current_brand = {
                        "name": "", 
                        "copy": "", 
                        "niche": "",
                        "description": "",
                        "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M"),
                        "conversation_id": str(uuid.uuid4())[:8],
                        "history": [],
                        "generation_options": {
                            "style": "professional",
                            "tone": "persuasive",
                            "length": "medium",
                            "include_offer": True,
                            "include_contact": True
                        }
                    }
                    st.session_state.current_options = []
                    st.session_state.selected_option_index = 0
                    st.rerun()
            
            st.divider()
            
            # Brand History from Database
            st.subheader("📁 Your Brands")
            
            if st.session_state.all_brands:
                for brand in st.session_state.all_brands:
                    brand_name = brand.get('name', 'Unnamed')[:20]
                    history_count = len(brand.get('history', []))
                    
                    if st.button(f"📄 {brand_name} ({history_count})", 
                               key=f"load_{brand.get('conversation_id', '')}", 
                               use_container_width=True):
                        st.session_state.current_brand = brand.copy()
                        st.session_state.current_options = []
                        st.session_state.selected_option_index = 0
                        st.rerun()
            else:
                st.info("No brands yet. Create your first one!")
            
            st.divider()
            
            # Database Stats
            try:
                conn = sqlite3.connect('brand_suite.db', check_same_thread=False)
                c = conn.cursor()
                c.execute("SELECT COUNT(*) FROM brands WHERE user_id = ?", (st.session_state.user_db_id,))
                brand_count = c.fetchone()[0]
                conn.close()
                
                st.caption(f"Brands in DB: {brand_count}")
            except:
                st.caption("Brands: Loading...")
            
            st.caption(f"Session: {st.session_state.session_id}")
        else:
            st.info("Login to access your brands")

def logout_user():
    """Logout current user"""
    # Save current brand before logout
    if (st.session_state.logged_in and 
        st.session_state.user_db_id and 
        st.session_state.current_brand.get('name')):
        
        save_brand_to_db(
            st.session_state.user_db_id, 
            st.session_state.current_brand
        )
    
    # Reset session
    st.session_state.logged_in = False
    st.session_state.username = ""
    st.session_state.user_id = ""
    st.session_state.user_db_id = None
    st.session_state.all_brands = []
    st.session_state.current_brand = {
        "name": "", 
        "copy": "", 
        "niche": "",
        "description": "",
        "timestamp": "",
        "conversation_id": str(uuid.uuid4())[:8],
        "history": [],
        "generation_options": {
            "style": "professional",
            "tone": "persuasive",
            "length": "medium",
            "include_offer": True,
            "include_contact": True
        }
    }
    st.session_state.current_options = []
    st.session_state.selected_option_index = 0
    st.session_state.last_save = time.time()
    st.rerun()

# --- Auto-save Function ---
def auto_save_brand():
    """Auto-save current brand to database"""
    if (st.session_state.logged_in and 
        st.session_state.user_db_id and 
        st.session_state.current_brand.get('name')):
        
        # Only save if we have actual content
        if (st.session_state.current_brand.get('copy') or 
            len(st.session_state.current_brand.get('history', [])) > 0):
            
            success = save_brand_to_db(
                st.session_state.user_db_id, 
                st.session_state.current_brand
            )
            
            if success:
                # Refresh brand list from DB
                st.session_state.all_brands = load_user_brands(st.session_state.user_db_id)
                st.session_state.last_save = time.time()
                return True
    
    return False

# --- Main App ---
def main():
    if not st.session_state.logged_in:
        show_auth_ui()
        return
    
    # Auto-save every 30 seconds
    current_time = time.time()
    if current_time - st.session_state.last_save > 30:  # 30 seconds
        if auto_save_brand():
            st.toast("💾 Auto-saved", icon="✅")
    
    # Main interface
    st.title("✨ AI Creative Brand Suite")
    
    sidebar()
    
    # API key status
    if not OPENROUTER_API_KEY:
        with st.expander("⚠️ Setup Instructions", expanded=False):
            st.markdown("""
            ### How to get API key:
            1. Go to [OpenRouter.ai](https://openrouter.ai) - FREE
            2. Sign up and get API key
            3. Create `.streamlit/secrets.toml`:
            ```toml
            OPENROUTER_API_KEY = "sk-or-v1-your-key"
            ```
            """)
    
    current_brand = st.session_state.current_brand
    gen_options = current_brand.get("generation_options", {})
    
    # Input section
    col1, col2 = st.columns([1, 1])
    
    with col1:
        b_name = st.text_input(
            "**Brand Name**", 
            value=current_brand["name"],
            placeholder="Enter brand name",
            key="brand_name_input"
        )
        
        b_niche = st.text_input(
            "**Industry/Niche**", 
            value=current_brand.get("niche", ""),
            placeholder="e.g., Tech, Fashion, Food",
            key="niche_input"
        )
    
    with col2:
        b_desc = st.text_area(
            "**Brand Description**", 
            value=current_brand.get("description", ""),
            placeholder="Describe your brand...",
            height=120,
            key="desc_input"
        )
    
    # Generation Settings
    st.subheader("⚙️ Generation Settings")
    
    opt_col1, opt_col2, opt_col3, opt_col4 = st.columns(4)
    
    with opt_col1:
        style = st.selectbox(
            "Writing Style",
            ["professional", "creative", "casual", "luxury", "minimalist"],
            index=["professional", "creative", "casual", "luxury", "minimalist"].index(gen_options.get("style", "professional"))
        )
    
    with opt_col2:
        tone = st.selectbox(
            "Tone",
            ["persuasive", "informative", "inspirational", "urgent", "humorous"],
            index=["persuasive", "informative", "inspirational", "urgent", "humorous"].index(gen_options.get("tone", "persuasive"))
        )
    
    with opt_col3:
        length = st.selectbox(
            "Length",
            ["short", "medium", "detailed"],
            index=["short", "medium", "detailed"].index(gen_options.get("length", "medium"))
        )
    
    with opt_col4:
        num_options = st.selectbox(
            "Options to Generate",
            [1, 2, 3, 4, 5],
            index=2
        )
    
    current_brand["generation_options"] = {
        "style": style,
        "tone": tone,
        "length": length,
        "include_offer": True,
        "include_contact": True
    }
    
    # Generate button
    st.subheader("🎯 Generate Content")
    
    col_gen1, col_gen2 = st.columns([4, 1])
    
    with col_gen1:
        if st.button("🚀 **Generate Multiple Options**", use_container_width=True, type="primary"):
            if not b_name.strip():
                st.error("❌ Please enter a brand name!")
            else:
                with st.spinner(f"Creating {num_options} creative variations..."):
                    # Update brand info
                    current_brand["name"] = b_name
                    current_brand["niche"] = b_niche
                    current_brand["description"] = b_desc
                    current_brand["timestamp"] = datetime.now().strftime("%Y-%m-%d %H:%M")
                    
                    # Create prompt
                    prompt = f"""
                    Create sales copy for: {b_name}
                    Industry: {b_niche}
                    Description: {b_desc}
                    
                    Style: {style}
                    Tone: {tone}
                    Length: {length}
                    
                    Make it engaging and professional.
                    """
                    
                    # Generate options
                    options = generate_multiple_options(prompt, num_options)
                    st.session_state.current_options = options
                    st.session_state.selected_option_index = 0
                    
                    if options:
                        current_brand["copy"] = options[0]
                        
                        # Add to history
                        history_entry = {
                            "type": "multiple_options",
                            "content": f"Generated {len(options)} options",
                            "options": options,
                            "timestamp": datetime.now().isoformat(),
                            "settings": current_brand["generation_options"]
                        }
                        current_brand["history"].append(history_entry)
                        
                        # Auto-save to database
                        auto_save_brand()
                    
                    st.success(f"✅ Generated {len(options)} creative options!")
    
    with col_gen2:
        if st.button("💾 Save Now", use_container_width=True):
            if auto_save_brand():
                st.success("Saved to database!")
            else:
                st.warning("Nothing to save")
    
    # Display options if available
    if st.session_state.current_options:
        st.divider()
        
        st.subheader(f"🎯 **{current_brand['name']}**")
        
        # Options tabs
        tabs = st.tabs([f"Option {i+1}" for i in range(len(st.session_state.current_options))])
        
        for i, tab in enumerate(tabs):
            with tab:
                option_content = st.session_state.current_options[i]
                st.markdown(option_content)
                
                col1, col2 = st.columns(2)
                with col1:
                    if st.button(f"📋 Copy", key=f"copy_{i}", use_container_width=True):
                        st.code(option_content, language="markdown")
                        st.toast(f"Option {i+1} copied!", icon="✅")
                with col2:
                    if st.button(f"✅ Select", key=f"select_{i}", use_container_width=True, type="primary"):
                        current_brand["copy"] = option_content
                        st.session_state.selected_option_index = i
                        auto_save_brand()
                        st.success(f"Option {i+1} selected!")
                        st.rerun()
        
        # Current selection
        st.divider()
        st.subheader("📝 Current Selected Content")
        
        if current_brand.get("copy"):
            st.markdown(current_brand["copy"])
            
            col_copy, col_save = st.columns(2)
            with col_copy:
                if st.button("📋 Copy Current", use_container_width=True):
                    st.code(current_brand["copy"], language="markdown")
                    st.toast("Copied to clipboard!", icon="✅")
            with col_save:
                if st.button("💾 Save This", use_container_width=True):
                    if auto_save_brand():
                        st.success("Saved!")
    
    # Conversation History
    if current_brand.get("history"):
        with st.expander("📜 Conversation History", expanded=False):
            history = current_brand.get("history", [])
            
            for i, entry in enumerate(reversed(history)):
                entry_type = entry.get('type', '')
                entry_time = entry.get('timestamp', '')
                
                if entry_time:
                    try:
                        dt = datetime.fromisoformat(entry_time.replace('Z', '+00:00'))
                        display_time = dt.strftime("%b %d, %H:%M")
                    except:
                        display_time = entry_time[-8:] if len(entry_time) > 8 else entry_time
                else:
                    display_time = ""
                
                if entry_type == "multiple_options":
                    options_count = len(entry.get('options', []))
                    with st.expander(f"📊 {display_time} - {options_count} options", expanded=(i==0)):
                        if st.button(f"🔄 Restore These Options", key=f"restore_{i}"):
                            st.session_state.current_options = entry.get('options', [])
                            if st.session_state.current_options:
                                current_brand["copy"] = st.session_state.current_options[0]
                                st.session_state.selected_option_index = 0
                                auto_save_brand()
                                st.success("Options restored!")
                                st.rerun()
    
    # Export/Import Section
    st.divider()
    
    col1, col2, col3 = st.columns(3)
    
    with col1:
        if current_brand.get("name"):
            export_data = {
                "brand": current_brand,
                "options": st.session_state.current_options,
                "exported_at": datetime.now().isoformat(),
                "user": st.session_state.username
            }
            
            st.download_button(
                label="💾 Export JSON",
                data=json.dumps(export_data, indent=2, default=str),
                file_name=f"{current_brand['name'].replace(' ', '_')}.json",
                mime="application/json",
                use_container_width=True
            )
    
    with col2:
        uploaded = st.file_uploader("📤 Import JSON", type=['json'], label_visibility="collapsed")
        if uploaded:
            try:
                import_data = json.load(uploaded)
                if "brand" in import_data:
                    st.session_state.current_brand = import_data["brand"]
                    st.session_state.current_options = import_data.get("options", [])
                    st.session_state.selected_option_index = 0
                    auto_save_brand()
                    st.success("Brand imported and saved!")
                    st.rerun()
            except Exception as e:
                st.error(f"Invalid file: {str(e)[:50]}")
    
    with col3:
        if st.button("🗑️ Clear Current", use_container_width=True):
            st.session_state.current_brand = {
                "name": "", 
                "copy": "", 
                "niche": "",
                "description": "",
                "timestamp": "",
                "conversation_id": str(uuid.uuid4())[:8],
                "history": [],
                "generation_options": {
                    "style": "professional",
                    "tone": "persuasive",
                    "length": "medium",
                    "include_offer": True,
                    "include_contact": True
                }
            }
            st.session_state.current_options = []
            st.session_state.selected_option_index = 0
            st.success("Cleared!")
            st.rerun()
    
    # Footer
    st.divider()
    
    # Auto-save status
    time_since_save = int(time.time() - st.session_state.last_save)
    save_status = "🟢" if time_since_save < 60 else "🟡" if time_since_save < 120 else "🔴"
    
    col_footer1, col_footer2 = st.columns([3, 1])
    with col_footer1:
        st.caption(f"✨ AI Brand Suite | User: {st.session_state.username} | Auto-save: {save_status}")
    with col_footer2:
        st.caption(f"DB: {len(st.session_state.all_brands)} brands")

# --- Check dependencies ---
def check_dependencies():
    try:
        import bcrypt
        import sqlite3
    except ImportError:
        import sys
        import subprocess
        subprocess.check_call([sys.executable, "-m", "pip", "install", "bcrypt"])

# --- Run the app ---
if __name__ == "__main__":
    check_dependencies()
    import bcrypt
    import sqlite3
    main()
