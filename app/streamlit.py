import os
import requests
import streamlit as st

# ---------------------------------------------------------
# Twiggy Genie - Streamlit frontend
# Converted from the HTML frontend while keeping the
# existing FastAPI token and chat API contract.
# ---------------------------------------------------------

API_BASE_URL = os.getenv("TWIGGY_API_BASE_URL", "http://127.0.0.1:8000").rstrip("/")
TOKEN_ENDPOINT = f"{API_BASE_URL}/api/eval/token"
CHAT_ENDPOINT = f"{API_BASE_URL}/api/chat"

st.set_page_config(
    page_title="Twiggy Genie | AI Food Concierge",
    page_icon="🧞",
    layout="centered",
    initial_sidebar_state="expanded",
)

# Theme styles: cream background, warm gold accents, serif headings.
st.markdown(
    """
    <style>
    @import url('https://fonts.googleapis.com/css2?family=DM+Sans:wght@400;500;600;700&family=Playfair+Display:wght@500;600;700&display=swap');

    :root {
        --cream: #fffaf0;
        --gold: #f7ad00;
        --gold-dark: #e89b00;
        --text: #28221e;
        --muted: #89817a;
    }
    .stApp {
        background:
            radial-gradient(ellipse at 5% 10%, #f9e4e6 0%, transparent 40%),
            radial-gradient(ellipse at 95% 15%, #f9e8df 0%, transparent 35%),
            radial-gradient(ellipse at 50% 100%, #fff0bd 0%, transparent 50%),
            var(--cream);
        color: var(--text);
        font-family: 'DM Sans', sans-serif;
    }
    h1, h2, h3 {
        font-family: 'Playfair Display', serif !important;
        color: var(--text);
    }
    .brand {
        text-align: center;
        font-size: 1.05rem;
        font-weight: 700;
        letter-spacing: -0.3px;
        padding: 0.2rem 0 1.2rem;
        border-bottom: 1px solid rgba(255,255,255,.8);
        margin-bottom: 2rem;
    }
    .brand span { color: var(--gold-dark); }
    .hero {
        text-align: center;
        background: rgba(255,255,255,.78);
        border: 1px solid rgba(255,255,255,.9);
        border-radius: 24px;
        padding: 2rem 1.5rem 1.5rem;
        box-shadow: 0 12px 40px rgba(102,77,44,.09);
        margin-bottom: 1.2rem;
    }
    .eyebrow {
        color: #b18a50;
        font-size: .72rem;
        font-weight: 700;
        letter-spacing: 3px;
        text-transform: uppercase;
    }
    .hero-title {
        font-family: 'Playfair Display', serif;
        font-size: clamp(2rem, 5vw, 2.7rem);
        line-height: 1.2;
        margin: .8rem 0;
    }
    .hero-title span { color: var(--gold-dark); }
    .hero-copy {
        color: var(--muted);
        line-height: 1.8;
        font-size: .92rem;
        max-width: 440px;
        margin: 0 auto;
    }
    .genie {
        width: 118px;
        height: 118px;
        border: 3px solid #eeb13c;
        border-radius: 50%;
        background: radial-gradient(circle, #fff7df, #fff0cf);
        display: flex;
        align-items: center;
        justify-content: center;
        margin: 1.5rem auto .8rem;
        font-size: 3.4rem;
        box-shadow: 0 0 0 10px #f9e9c340, 0 0 35px #efb74720;
    }
    .caption {
        font-family: 'Playfair Display', serif;
        font-size: .9rem;
        text-align: center;
        margin-bottom: .6rem;
    }
    div.stButton > button[kind="primary"],
    div.stFormSubmitButton > button {
        background: #f7ad00;
        color: white;
        border: 0;
        border-radius: 12px;
        font-weight: 700;
        min-height: 2.8rem;
    }
    div.stButton > button[kind="primary"]:hover,
    div.stFormSubmitButton > button:hover {
        background: #e89b00;
        color: white;
        border: 0;
    }
    [data-testid="stChatMessage"] {
        background: rgba(255,255,255,.78);
        border: 1px solid rgba(255,255,255,.9);
        border-radius: 16px;
        padding: .6rem .8rem;
    }
    .section-label {
        color: #89817a;
        font-size: .72rem;
        font-weight: 700;
        letter-spacing: 1.5px;
        margin: .5rem 0;
    }
    .stTextInput input, .stNumberInput input, .stSelectbox div[data-baseweb="select"] {
        border-radius: 11px;
    }
    #MainMenu, footer, header[data-testid="stHeader"] {
    visibility: hidden;
    height: 0;
    }
    </style>
    """,
    unsafe_allow_html=True,
)

# ---------------------------------------------------------
# Session state
# ---------------------------------------------------------
defaults = {
    "token": None,
    "profile": None,
    "messages": [],
    "tool_calls": [],
    "awaiting_confirmation": False,
    "busy": False,
}
for key, value in defaults.items():
    if key not in st.session_state:
        st.session_state[key] = value


def create_profile(profile: dict) -> None:
    """Create a user profile and obtain the API token."""
    response = requests.post(TOKEN_ENDPOINT, json=profile, timeout=30)
    if not response.ok:
        try:
            detail = response.json().get("detail", response.text)
        except ValueError:
            detail = response.text
        raise RuntimeError(f"Profile creation failed ({response.status_code}): {detail}")

    data = response.json()
    token = data.get("token")
    if not token:
        raise RuntimeError("The API response did not contain a token.")

    st.session_state.token = token
    st.session_state.profile = profile
    st.session_state.messages = [
        {
            "role": "assistant",
            "content": (
                "Hello! 👋 I'm Twiggy Genie, your personal food concierge.\n\n"
                "I've got your preferences. What are you craving today?"
            ),
        }
    ]
    st.session_state.tool_calls = []
    st.session_state.awaiting_confirmation = False


def send_message(message: str) -> None:
    """Send a message to the existing FastAPI chat endpoint."""
    message = message.strip()
    if not message or not st.session_state.token:
        return

    st.session_state.messages.append({"role": "user", "content": message})

    try:
        response = requests.post(
            CHAT_ENDPOINT,
            json={"token": st.session_state.token, "message": message},
            timeout=120,
        )
        if not response.ok:
            try:
                detail = response.json().get("detail", response.text)
            except ValueError:
                detail = response.text
            raise RuntimeError(f"Chat request failed ({response.status_code}): {detail}")

        data = response.json()
        reply = data.get("reply") or "I couldn't generate a response. Please try again."
        st.session_state.messages.append({"role": "assistant", "content": reply})
        st.session_state.tool_calls = data.get("tool_calls", [])
        st.session_state.awaiting_confirmation = bool(data.get("awaiting_confirmation", False))

    except requests.RequestException as exc:
        st.session_state.messages.append(
            {"role": "assistant", "content": f"⚠️ Could not connect to the API: {exc}"}
        )
    except Exception as exc:
        st.session_state.messages.append(
            {"role": "assistant", "content": f"⚠️ Something went wrong: {exc}"}
        )


# ---------------------------------------------------------
# Header
# ---------------------------------------------------------
st.markdown(
    '<div class="brand">🧞 Twiggy <span>Genie</span> &nbsp; · &nbsp; '
    '<span style="color:#89817a;font-weight:400">Your Personal Food Concierge</span></div>',
    unsafe_allow_html=True,
)

# ---------------------------------------------------------
# Profile setup screen
# ---------------------------------------------------------
if not st.session_state.token:
    st.markdown(
        """
        <div class="hero">
            <div class="eyebrow">Welcome to Twiggy Genie</div>
            <div class="hero-title">I'm Your Personal<br><span>Food Concierge.</span></div>
            <p class="hero-copy">Tell me what you're craving.
            I'll find the perfect food, restaurants and deals for you.</p>
            <div class="genie">🧞</div>
            <div class="caption">AI-Powered Food Ordering</div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    st.markdown("### ✨ Let's personalize your experience")
    with st.form("profile_form"):
        col1, col2 = st.columns(2)
        with col1:
            diet = st.selectbox(
                "Food preference",
                ["veg", "jain", "eggetarian", "nonveg"],
                format_func=lambda x: {
                    "veg": "Vegetarian",
                    "jain": "Jain",
                    "eggetarian": "Eggetarian",
                    "nonveg": "Non-Vegetarian",
                }[x],
            )
            city = st.text_input("Your city", value="Chennai")
        with col2:
            allergens_text = st.text_input("Allergens", placeholder="peanut, dairy")
            budget = st.number_input("Budget (₹)", min_value=0, value=500, step=50)

        submitted = st.form_submit_button(
            "Start My Food Journey →", type="primary", use_container_width=True
        )

    if submitted:
        profile = {
            "diet": diet,
            "allergens": [item.strip() for item in allergens_text.split(",") if item.strip()],
            "city": city.strip() or "Chennai",
            "budget": float(budget),
            # Kept consistent with the original HTML's Chennai fallback coordinates.
            # Replace these with real location input/geocoding before production use.
            "user_lat": 13.0827,
            "user_lng": 80.2707,
        }
        try:
            with st.spinner("Creating your profile..."):
                create_profile(profile)
            st.rerun()
        except Exception as exc:
            st.error(str(exc))

# ---------------------------------------------------------
# Chat screen
# ---------------------------------------------------------
else:
    profile = st.session_state.profile or {}
    st.caption(
        f"📍 {profile.get('city', '—')}  ·  "
        f"🥗 {profile.get('diet', '—')}  ·  "
        f"💰 Budget ₹{profile.get('budget', 0):,.0f}"
    )

    st.markdown("### 🧞 Food Chat")
    st.caption("Your Genie is ready")

    st.markdown('<div class="section-label">QUICK SUGGESTIONS</div>', unsafe_allow_html=True)
    suggestions = [
        ("🥗 Vegetarian Food", "Find vegetarian restaurants near me"),
        ("⚡ Under 20 Mins", "Suggest food under 20 minutes"),
        ("💰 Budget Meals", "Find food within my budget"),
        ("🥑 Healthy Dinner", "Suggest something healthy for dinner"),
        ("🍕 Popular Dishes", f"Show me popular dishes in {profile.get('city', 'Chennai')}"),
    ]
    suggestion_cols = st.columns(2)
    for index, (label, query) in enumerate(suggestions):
        with suggestion_cols[index % 2]:
            if st.button(label, key=f"suggestion_{index}", use_container_width=True):
                with st.spinner("Your Genie is thinking..."):
                    send_message(query)
                st.rerun()

    st.divider()

    for message in st.session_state.messages:
        avatar = "🧞" if message["role"] == "assistant" else "🙂"
        with st.chat_message(message["role"], avatar=avatar):
            st.markdown(message["content"])

    if st.session_state.awaiting_confirmation:
        st.warning("Your order is waiting for confirmation. Review the details in the chat before confirming.")
        if st.button("✓ Confirm Order", type="primary", use_container_width=True):
            with st.spinner("Confirming your order..."):
                send_message("yes")
            st.rerun()

    user_message = st.chat_input("Ask me anything about food...")
    if user_message:
        with st.spinner("Your Genie is thinking..."):
            send_message(user_message)
        st.rerun()

    with st.expander("⚙️ AI Activity & Tool Calls"):
        if st.session_state.tool_calls:
            for tool in st.session_state.tool_calls:
                tool_name = tool.get("tool", "Tool")
                duration = tool.get("duration_seconds")
                if duration is not None:
                    st.write(f"• **{tool_name}** · {duration}s")
                else:
                    st.write(f"• **{tool_name}**")
        else:
            st.caption("Tool activity will appear here after your first request.")

    if st.button("Start a new session", type="secondary"):
        for key in defaults:
            st.session_state[key] = defaults[key]
        st.rerun()

    st.caption("✦ Powered by Gemini AI · Twiggy Genie · Food made personal")
