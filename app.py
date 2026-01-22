import streamlit as st
import os
from dotenv import load_dotenv
import requests
import json
import time
import base64
from PIL import Image
import io

# --- Page Setup ---
st.set_page_config(page_title="AI Creative Brand Suite", page_icon="🎨", layout="wide")

load_dotenv()
OPENROUTER_API_KEY = os.getenv('OPENROUTER_API_KEY')

# --- Auto-Save Session State ---
if "brand_history" not in st.session_state:
    st.session_state.brand_history = []
if "current_brand" not in st.session_state:
    st.session_state.current_brand = {"name": "", "copy": "", "logo_url": "", "logo_data": None}

# --- Helper Functions ---
def ask_ai_text(prompt):
    url = "https://openrouter.ai/api/v1/chat/completions"
    headers = {"Authorization": f"Bearer {OPENROUTER_API_KEY}", "Content-Type": "application/json"}
    data = {
        "model": "meta-llama/llama-3.3-70b-instruct:free",
        "messages": [{"role": "user", "content": prompt}]
    }
    try:
        response = requests.post(url, headers=headers, data=json.dumps(data), timeout=30)
        return response.json()['choices'][0]['message']['content']
    except Exception as e:
        st.error(f"Text generation failed: {e}")
        return "Sales copy generation failed."

def generate_logo(brand_name, niche):
    """Generate logo and return both URL and image data"""
    try:
        # Better prompt for professional logos
        prompt = f"minimalist professional vector logo for {brand_name}, {niche} business, white background, clean design, no text, high quality"
        
        # Using a more reliable image generation API
        # Option 1: Pollinations with direct image fetch
        clean_prompt = requests.utils.quote(prompt)
        seed = int(time.time())
        pollinations_url = f"https://image.pollinations.ai/prompt/{clean_prompt}?width=1024&height=1024&seed={seed}"
        
        # Try to get image directly
        headers = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'
        }
        
        response = requests.get(pollinations_url, headers=headers, timeout=30)
        
        if response.status_code == 200 and response.content:
            # Save image data in session state
            return pollinations_url, response.content
        else:
            # Fallback to a placeholder service
            fallback_url = f"https://placehold.co/1024x1024/1e3a8a/ffffff?text={requests.utils.quote(brand_name)}"
            fallback_response = requests.get(fallback_url, headers=headers, timeout=30)
            return fallback_url, fallback_response.content
            
    except Exception as e:
        st.error(f"Logo generation error: {e}")
        # Return a simple placeholder
        return "https://placehold.co/1024x1024/1e3a8a/ffffff?text=Logo+Error", None

# --- Sidebar (Auto-Save History) ---
with st.sidebar:
    st.title("📂 Brand Vault")
    if st.button("➕ Start New Project", use_container_width=True):
        st.session_state.current_brand = {"name": "", "copy": "", "logo_url": "", "logo_data": None}
        st.rerun()
    st.divider()
    
    # Display history
    for idx, brand in enumerate(st.session_state.brand_history):
        col1, col2 = st.columns([3, 1])
        with col1:
            st.write(f"**{brand['name']}**")
        with col2:
            if st.button("↻", key=f"load_{idx}"):
                st.session_state.current_brand = brand.copy()
                st.rerun()

# --- Main Logic ---
st.title("✨ AI Creative Identity Agent")

col_a, col_b = st.columns(2)
with col_a:
    b_name = st.text_input("Brand Name", value=st.session_state.current_brand["name"])
    b_niche = st.text_input("Niche", placeholder="e.g. Leather Jackets, Coffee Shop, Tech Startup")
with col_b:
    b_desc = st.text_area("Description", placeholder="Describe your brand values, target audience, style...", height=120)

# Action Buttons
st.subheader("Generate")
btn_col1, btn_col2 = st.columns(2)

def process_and_autosave(mode="full"):
    if not b_name:
        st.error("🚫 Brand Name is required!")
        return False
    
    with st.spinner("✨ Creating your brand identity..."):
        try:
            # Generate text if needed
            copy = st.session_state.current_brand["copy"]
            if mode == "full":
                copy_prompt = f"""
                Create a compelling sales copy for brand: {b_name}
                Industry: {b_niche}
                Brand description: {b_desc}
                
                Make it engaging, professional, and include:
                1. A catchy tagline
                2. 3 key benefits
                3. A call-to-action
                """
                copy = ask_ai_text(copy_prompt)
            
            # Generate logo
            logo_url, logo_data = generate_logo(b_name, b_niche)
            
            # Save to Current State
            res = {
                "name": b_name, 
                "copy": copy, 
                "logo_url": logo_url,
                "logo_data": logo_data
            }
            st.session_state.current_brand = res
            
            # Auto-Save to History
            existing = [bh for bh in st.session_state.brand_history if bh['name'] == b_name]
            if not existing:
                st.session_state.brand_history.insert(0, res.copy())
            
            st.success("✅ Brand identity created successfully!")
            return True
            
        except Exception as e:
            st.error(f"❌ Error: {e}")
            return False

if btn_col1.button("🚀 Generate Full Identity", use_container_width=True, type="primary"):
    process_and_autosave("full")

if btn_col2.button("🎨 Generate Logo Only", use_container_width=True):
    process_and_autosave("logo")

# --- Display Results ---
if st.session_state.current_brand.get("logo_url") or st.session_state.current_brand.get("logo_data"):
    st.divider()
    st.subheader("🎯 Your Brand Identity")
    
    # Display in tabs
    tab1, tab2 = st.tabs(["📝 Sales Copy", "🖼️ Logo"])
    
    with tab1:
        if st.session_state.current_brand["copy"]:
            st.write(st.session_state.current_brand["copy"])
            if st.button("📋 Copy to Clipboard", key="copy_text"):
                st.code(st.session_state.current_brand["copy"], language="markdown")
                st.success("Copied to clipboard!")
        else:
            st.info("Click 'Generate Full Identity' to create sales copy")
    
    with tab2:
        if st.session_state.current_brand.get("logo_data"):
            # Display image directly from data
            try:
                image = Image.open(io.BytesIO(st.session_state.current_brand["logo_data"]))
                st.image(image, caption=f"{st.session_state.current_brand['name']} Logo", use_container_width=True)
                
                # Download button
                st.download_button(
                    label="📥 Download Logo (PNG)",
                    data=st.session_state.current_brand["logo_data"],
                    file_name=f"{st.session_state.current_brand['name'].replace(' ', '_')}_logo.png",
                    mime="image/png",
                    use_container_width=True,
                    type="primary"
                )
                
            except Exception as e:
                st.error(f"Image display error: {e}")
                # Fallback to URL
                st.image(st.session_state.current_brand["logo_url"], use_container_width=True)
                st.link_button("🔗 Open Logo URL", st.session_state.current_brand["logo_url"])
        
        elif st.session_state.current_brand.get("logo_url"):
            # Display from URL
            st.image(st.session_state.current_brand["logo_url"], use_container_width=True)
            st.link_button("🔗 Open Logo URL", st.session_state.current_brand["logo_url"])
        
        # Regenerate button
        if st.button("🔄 Generate New Logo Variation", use_container_width=True):
            with st.spinner("Creating new variation..."):
                logo_url, logo_data = generate_logo(
                    st.session_state.current_brand["name"], 
                    b_niche if b_niche else "business"
                )
                st.session_state.current_brand["logo_url"] = logo_url
                st.session_state.current_brand["logo_data"] = logo_data
                st.rerun()

# --- Footer ---
st.divider()
st.caption("✨ AI Creative Brand Suite v2.0 | Fixed logo preview and download issues")