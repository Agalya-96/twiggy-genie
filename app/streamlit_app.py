import sys
from pathlib import Path

# Add the commerce-api project root to Python's import path
PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))
import base64
import asyncio
import httpx
import re
import streamlit as st

from app import gemini_mcp_agent as genie
import html


# --------------------------------------------------
# 1. Page Configuration & Paths
# --------------------------------------------------


st.set_page_config(
    page_title="Twiggy Genie — AI Food Ordering Assistant",
    page_icon="🥄",
    layout="wide",
    initial_sidebar_state="expanded",
)

APP_DIR = Path(__file__).resolve().parent
ASSETS_DIR = APP_DIR / "assets"

CITIES = ["Chennai", "Bengaluru", "Delhi", "Hyderabad", "Mumbai", "Pune"]
DIETS = ["veg", "jain", "eggetarian", "nonveg"]
ALLERGEN_OPTIONS = ["Peanuts", "Milk", "Wheat", "Soy", "Eggs", "Seafood"]
ORDER_STAGES = ["PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED"]

API_BASE_URL = "http://127.0.0.1:8000"

CITY_COORDINATES = {
    "Chennai": (13.0827, 80.2707),
    "Bengaluru": (12.9716, 77.5946),
    "Delhi": (28.6139, 77.2090),
    "Hyderabad": (17.3850, 78.4867),
    "Mumbai": (19.0760, 72.8777),
    "Pune": (18.5204, 73.8567),
}


@st.cache_data(show_spinner=False)
def img_to_data_uri(filename: str) -> str:
    path = ASSETS_DIR / filename
    if not path.exists():
        return ""
    encoded = base64.b64encode(path.read_bytes()).decode("ascii")
    return f"data:image/jpeg;base64,{encoded}"


# --------------------------------------------------
# 2. Initialize Session State
# --------------------------------------------------

if "messages" not in st.session_state:
    st.session_state.messages = []

if "cart" not in st.session_state:
    st.session_state.cart = []

if "tool_logs" not in st.session_state:
    st.session_state.tool_logs = []

if "confirmation_id" not in st.session_state:
    st.session_state.confirmation_id = None

if "order_status" not in st.session_state:
    st.session_state.order_status = None

if "pending_prompt" not in st.session_state:
    st.session_state.pending_prompt = None

if "diet" not in st.session_state:
    st.session_state.diet = "veg"

if "city" not in st.session_state:
    st.session_state.city = "Chennai"

if "budget" not in st.session_state:
    st.session_state.budget = 500

if "allergens" not in st.session_state:
    st.session_state.allergens = []

if "user_token" not in st.session_state:
    st.session_state.user_token = None

if "profile_signature" not in st.session_state:
    st.session_state.profile_signature = None

if "agent_contents" not in st.session_state:
    st.session_state.agent_contents = []

if "order_state" not in st.session_state:
    st.session_state.order_state = {
        "pending_confirmation_id": None,
        "awaiting_confirmation": False,
    }

if "current_order_id" not in st.session_state:
    st.session_state.current_order_id = None

if "profile_created" not in st.session_state:
    st.session_state.profile_created = False


hero_uri = img_to_data_uri("hero_food_spread.jpg")


# --------------------------------------------------
# 3. Gemini + MCP Integration
# --------------------------------------------------

def get_current_profile():
    """Build the profile expected by POST /api/eval/token."""

    latitude, longitude = CITY_COORDINATES[
        st.session_state.city
    ]

    return {
        "diet": st.session_state.diet,
        "allergens": st.session_state.allergens,
        "city": st.session_state.city,
        "budget": float(st.session_state.budget),
        "user_lat": latitude,
        "user_lng": longitude,
    }


def ensure_user_token():
    """Create an authenticated user when the profile changes."""

    profile = get_current_profile()

    signature = (
        profile["diet"],
        tuple(sorted(profile["allergens"])),
        profile["city"],
        profile["budget"],
    )

    if signature != st.session_state.profile_signature:

        token = asyncio.run(
            genie.create_user_session(profile)
        )

        st.session_state.user_token = token
        st.session_state.profile_signature = signature

        # Reset agent conversation and pending order state
        # because this is a new authenticated user.
        st.session_state.agent_contents = []

        st.session_state.order_state = {
            "pending_confirmation_id": None,
            "awaiting_confirmation": False,
        }

        st.session_state.cart = []
        st.session_state.confirmation_id = None
        st.session_state.current_order_id = None


async def process_ui_message_async(user_message, tool_call_log):
    """Connect to Gemini and MCP for one user message."""

    gemini_client = genie.genai.Client(
        api_key=genie.GEMINI_API_KEY
    )

    async with gemini_client.aio as gemini:

        async with genie.streamable_http_client(
            genie.MCP_SERVER_URL
        ) as (read_stream, write_stream, _):

            async with genie.ClientSession(
                read_stream,
                write_stream
            ) as session:

                await session.initialize()

                result = await session.list_tools()

                gemini_tools = (
                    genie.convert_mcp_tools_to_gemini(
                        result.tools
                    )
                )

                response = await genie.process_agent_message(
                    user_message=user_message,
                    session=session,
                    gemini=gemini,
                    gemini_tools=gemini_tools,
                    user_token=st.session_state.user_token,
                    contents=st.session_state.agent_contents,
                    order_state=st.session_state.order_state,
                    tool_call_log=tool_call_log,
                )

                return response


def process_ui_message(user_message):
    """Synchronous Streamlit wrapper around the async agent."""

    tool_call_log = []

    response = asyncio.run(
        process_ui_message_async(
            user_message,
            tool_call_log
        )
    )

    return response, tool_call_log

# --------------------------------------------------
# 3. Global Theme CSS (MoodEats Aesthetic)
# --------------------------------------------------

st.markdown(
    """
<style>
@import url('https://fonts.googleapis.com/css2?family=Caveat:wght@600;700&family=Playfair+Display:ital,wght@0,700;1,700&family=Plus+Jakarta+Sans:wght@400;500;600;700;800&display=swap');

:root {
  --bg-cream: #FCF6EE;
  --burgundy: #7B1D36;
  --burgundy-dark: #4A1220;
  --burgundy-hover: #63162A;
  --peach: #FAD0BC;
  --peach-soft: #FDE5DA;
  --coral: #EE9B7E;
  --mint: #DDF0E3;
  --mint-soft: #ECF6EF;
  --border-warm: #EFE3D6;
  --text-muted: #76605A;
}

html, body, [class*="css"], .stApp {
  background-color: var(--bg-cream) !important;
  font-family: 'Plus Jakarta Sans', -apple-system, BlinkMacSystemFont, sans-serif !important;
  color: var(--burgundy-dark);
}

#MainMenu, footer, header[data-testid="stHeader"] {
  visibility: hidden;
  height: 0;
}

.block-container {
  max-width: 1180px !important;
  padding-top: 0.7rem !important;
  padding-bottom: 5.5rem !important;
  padding-left: 1.4rem !important;
  padding-right: 1.4rem !important;
}

section[data-testid="stSidebar"] {
  background-color: #FAF1E6 !important;
  border-right: 1px solid var(--border-warm);
}

/* Header */
.tg-brand {
  text-align: center;
  line-height: 1.05;
}
.tg-brand-title {
  font-family: 'Playfair Display', Georgia, serif;
  font-style: italic;
  font-weight: 700;
  font-size: 1.85rem;
  color: var(--burgundy-dark);
}
.tg-brand-sub {
  font-size: 0.74rem;
  color: var(--text-muted);
  font-weight: 500;
  margin-top: 0.12rem;
}

.tg-pill {
  display: inline-flex;
  align-items: center;
  gap: 0.4rem;
  background: #FFFFFF;
  border: 1px solid var(--border-warm);
  border-radius: 999px;
  padding: 0.36rem 0.85rem;
  font-size: 0.78rem;
  font-weight: 700;
  color: var(--burgundy-dark);
  box-shadow: 0 3px 12px rgba(74, 18, 32, 0.06);
}

/* Compact AI Assistant Hero Strip */
.tg-hero {
  position: relative;
  border-radius: 22px;
  overflow: hidden;
  min-height: 170px;
  background: linear-gradient(100deg, #FDF6EC 0%, #FBF2E4 42%, #DFEFE5 100%);
  border: 1px solid var(--border-warm);
  box-shadow: 0 8px 24px rgba(74, 18, 32, 0.06);
  margin: 0.55rem 0 0.85rem 0;
  display: flex;
  align-items: center;
}
.tg-hero-bg {
  position: absolute;
  inset: 0;
  width: 100%;
  height: 100%;
  object-fit: cover;
  object-position: center right;
  z-index: 0;
}
.tg-hero-scrim {
  position: absolute;
  inset: 0;
  background: linear-gradient(90deg, rgba(252,246,238,0.97) 0%, rgba(252,246,238,0.90) 38%, rgba(252,246,238,0.18) 65%, rgba(252,246,238,0.0) 100%);
  z-index: 1;
}
.tg-hero-content {
  position: relative;
  z-index: 2;
  padding: 1.3rem 2rem;
  max-width: 540px;
}
.tg-hero-title {
  font-size: 2rem;
  font-weight: 800;
  line-height: 1.08;
  letter-spacing: -0.02em;
  margin: 0 0 0.35rem 0;
  color: var(--burgundy-dark);
}
.tg-hero-coral {
  color: #EC9A7C;
}
.tg-hero-sub {
  font-size: 0.86rem;
  color: #5C3D39;
  font-weight: 500;
  margin: 0;
}
.tg-hero-badge {
  position: absolute;
  top: 16px;
  right: 22px;
  z-index: 3;
  background: rgba(221, 240, 227, 0.96);
  color: #2E523C;
  font-size: 0.72rem;
  font-weight: 800;
  padding: 0.32rem 0.78rem;
  border-radius: 999px;
  box-shadow: 0 4px 14px rgba(46, 82, 60, 0.14);
}

/* Buttons (quick prompt pills) */
div.stButton > button {
  border-radius: 999px !important;
  font-family: 'Plus Jakarta Sans', sans-serif !important;
  font-weight: 700 !important;
  font-size: 0.78rem !important;
  border: 1px solid var(--border-warm) !important;
  background: #FFFFFF !important;
  color: var(--burgundy-dark) !important;
  box-shadow: 0 2px 8px rgba(74, 18, 32, 0.04) !important;
  transition: all 0.16s ease !important;
}
div.stButton > button:hover {
  border-color: var(--burgundy) !important;
  color: var(--burgundy) !important;
  transform: translateY(-1px);
}
div.stButton > button[kind="primary"] {
  background: var(--burgundy) !important;
  border-color: var(--burgundy) !important;
  color: #FFFFFF !important;
}
div.stButton > button[kind="primary"]:hover {
  background: var(--burgundy-hover) !important;
  color: #FFFFFF !important;
}

/* Panel cards */
.tg-panel {
  background: #FFFFFF;
  border: 1px solid var(--border-warm);
  border-radius: 20px;
  padding: 1rem 1.15rem;
  box-shadow: 0 6px 20px rgba(74, 18, 32, 0.05);
  margin-bottom: 0.85rem;
}
.tg-panel-title {
  font-size: 0.98rem;
  font-weight: 800;
  color: var(--burgundy-dark);
  margin-bottom: 0.55rem;
  display: flex;
  align-items: center;
  justify-content: space-between;
}
.tg-chip-mint {
  background: var(--mint);
  color: #2C503A;
  font-size: 0.68rem;
  font-weight: 700;
  padding: 0.2rem 0.55rem;
  border-radius: 999px;
}
.tg-chip-peach {
  background: var(--peach-soft);
  color: var(--burgundy);
  font-size: 0.68rem;
  font-weight: 700;
  padding: 0.2rem 0.55rem;
  border-radius: 999px;
}

/* Cart item rows */
.tg-cart-row {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 0.45rem 0;
  border-bottom: 1px dashed var(--border-warm);
  font-size: 0.84rem;
}
.tg-cart-row:last-child {
  border-bottom: none;
}

/* Tool call trace cards */
.tg-tool-row {
  background: var(--mint-soft);
  border: 1px solid #D1E7D8;
  border-radius: 12px;
  padding: 0.45rem 0.7rem;
  margin-bottom: 0.4rem;
  font-size: 0.76rem;
  color: #2B4B37;
}
.tg-tool-name {
  font-weight: 800;
  color: var(--burgundy-dark);
  font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
}

/* Welcome card inside empty chat */
.tg-welcome {
  background: linear-gradient(135deg, #FDE5DA 0%, #FCF6EE 55%, #EBF5EE 100%);
  border: 1px solid var(--border-warm);
  border-radius: 16px;
  padding: 1.1rem 1.25rem;
  margin-bottom: 0.65rem;
}
.tg-welcome-script {
  font-family: 'Caveat', cursive;
  font-size: 1.45rem;
  color: var(--burgundy);
  line-height: 1.1;
}

/* Chat message bubbles */
div[data-testid="stChatMessage"] {
  background: #FCF8F3 !important;
  border: 1px solid var(--border-warm) !important;
  border-radius: 16px !important;
  padding: 0.65rem 0.9rem !important;
  margin-bottom: 0.45rem !important;
}

/* Guardrail strip inside sidebar/panel */
.tg-guardrail {
  display: none;
  background: var(--mint);
  color: #2A4C37;
  font-size: 0.7rem;
  font-weight: 700;
  padding: 0.18rem 0.52rem;
  border-radius: 999px;
  margin: 0.15rem 0.2rem 0.15rem 0;
}

/* Lifecycle tracker */
.tg-lifecycle {
  display: flex;
  gap: 0.25rem;
  flex-wrap: wrap;
  margin-top: 0.45rem;
}
.tg-stage {
  font-size: 0.62rem;
  font-weight: 700;
  padding: 0.2rem 0.45rem;
  border-radius: 999px;
  background: #F4EAE0;
  color: #7D6660;
}
.tg-stage-active {
  background: var(--burgundy);
  color: #FFFFFF;
}

/* Fixed Burgundy Bottom Bar */
.tg-bottom-bar {
  position: fixed;
  bottom: 0;
  left: 0;
  right: 0;
  background: var(--burgundy);
  color: #FFFFFF;
  z-index: 999;
  padding: 0.5rem 1.8rem;
  display: flex;
  align-items: center;
  justify-content: space-between;
  box-shadow: 0 -6px 24px rgba(74, 18, 32, 0.22);
}
.tg-bottom-script {
  font-family: 'Caveat', cursive;
  font-size: 1.3rem;
  color: #FDE5DA;
  border: 1.5px solid rgba(253, 229, 218, 0.5);
  border-radius: 999px;
  padding: 0.08rem 0.75rem;
  transform: rotate(-3deg);
}
.tg-bottom-mid {
  font-size: 0.78rem;
  font-weight: 600;
  color: rgba(255, 255, 255, 0.94);
  display: flex;
  align-items: center;
  gap: 1.1rem;
}
.tg-bottom-pill {
  background: #FAD0BC;
  color: var(--burgundy-dark);
  border-radius: 999px;
  padding: 0.28rem 0.9rem;
  font-weight: 800;
  font-size: 0.8rem;
}
</style>
""",
    unsafe_allow_html=True,
)


# --------------------------------------------------
# 4. Sidebar — User Profile & Guardrails
# --------------------------------------------------

with st.sidebar:
    st.markdown("### 👤 Your Profile")

    st.session_state.diet = st.selectbox(
        "Dietary preference",
        DIETS,
        index=DIETS.index(st.session_state.diet),
    )

    st.session_state.city = st.selectbox(
        "Delivery city",
        CITIES,
        index=CITIES.index(st.session_state.city),
    )

    st.session_state.budget = st.number_input(
        "Default budget (₹)",
        min_value=50,
        value=int(st.session_state.budget),
        step=50,
    )

    st.session_state.allergens = st.multiselect(
        "Allergies (hard-blocked)",
        ALLERGEN_OPTIONS,
        default=st.session_state.allergens,
    )

    if st.button("Start"):
        body={"diet":diet,"allergens":allergens,"city":city,"budget":budget}
        r=requests.post(API +"/api/eval/token",json=body,timeout=30)
        st.rerun()
    

    st.divider()

    if not st.session_state.profile_created:

        if st.button(
            "Create My Profile →",
            type="primary",
            use_container_width=True
        ):
            try:
                with st.spinner("Creating your profile..."):
                    ensure_user_token()

                    if st.session_state.user_token:
                        st.session_state.profile_created = True
                        st.success("Your profile is ready!")
                        st.rerun()

            except Exception as error:
                st.error(f"Profile creation failed: {error}")

    else:
        st.success("✓ Profile created")

        if st.button("Update Profile", use_container_width=True):
            st.session_state.profile_created = False
            st.rerun()

    st.divider()

    st.markdown("### 🛡️ Active Guardrails")

    allergen_label = (
        ", ".join(st.session_state.allergens)
        if st.session_state.allergens
        else "None set"
    )

    st.markdown(
        f"""
        <div>
          <span class="tg-guardrail">Diet: {html.escape(st.session_state.diet.upper())}</span>
          <span class="tg-guardrail">Budget: ₹{st.session_state.budget}</span>
          <span class="tg-guardrail">Allergens: {html.escape(allergen_label)}</span>
          <span class="tg-guardrail">Order confirmation required</span>
          <span class="tg-guardrail">Prompt-injection shield</span>
        </div>
        """,
        unsafe_allow_html=True,
    )

    st.divider()

    if st.button("🧹 Clear Conversation", use_container_width=True):
        st.session_state.messages = []
        st.session_state.tool_logs = []
        st.session_state.confirmation_id = None
        st.rerun()

    st.caption("Twiggy Genie · AI Ordering Assistant over MCP")


# --------------------------------------------------
# 5. Profile-First Welcome Screen
# --------------------------------------------------

if not st.session_state.profile_created:

    st.markdown(
        """
        <div class="tg-hero">
          <div class="tg-hero-content">
            <div class="tg-hero-title">
              Welcome to <span class="tg-hero-coral">Twiggy Genie!</span> ♡
            </div>
            <p class="tg-hero-sub">
              Your personal AI food ordering assistant.
              Set up your food preferences in the sidebar to get started.
            </p>
          </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    st.markdown("### 🍽️ Let's personalise your food experience")

    st.info(
        "Complete your diet, delivery city, budget and allergy "
        "preferences in the left sidebar, then click Create My Profile."
    )

    st.stop()


# --------------------------------------------------
# 5. Top Header Bar
# --------------------------------------------------

cart_count = sum(item["quantity"] for item in st.session_state.cart)
cart_total = sum(item["price"] * item["quantity"] for item in st.session_state.cart)

h_left, h_mid, h_right = st.columns([1.6, 4, 1.8], vertical_alignment="center")
with h_left:
    st.markdown(
        f'<span class="tg-pill">🛡️ {html.escape(st.session_state.diet.title())} · ≤ ₹{st.session_state.budget}</span>',
        unsafe_allow_html=True,
    )
with h_mid:
    st.markdown(
        """
        <div class="tg-brand">
          <div class="tg-brand-title">🥄 Twiggy Genie</div>
          <div class="tg-brand-sub">Your AI Food Ordering Assistant · Powered by MCP</div>
        </div>
        """,
        unsafe_allow_html=True,
    )
with h_right:
    st.markdown(
        f'<div style="text-align:right;"><span class="tg-pill">📍 Deliver to {html.escape(st.session_state.city)}</span></div>',
        unsafe_allow_html=True,
    )

# --------------------------------------------------
# 6. Compact Hero Banner
# --------------------------------------------------

hero_img_tag = f'<img src="{hero_uri}" class="tg-hero-bg" alt="Food spread" />' if hero_uri else ""
st.markdown(
    f"""
    <div class="tg-hero">
      {hero_img_tag}
      <div class="tg-hero-scrim"></div>
      <div class="tg-hero-badge">💚 Safe · Allergy-Aware · MCP</div>
      <div class="tg-hero-content">
        <div class="tg-hero-title">
          What Are You <span class="tg-hero-coral">Hungry For</span> Today? ♡
        </div>
        <p class="tg-hero-sub">
          Just tell Genie what you crave — spicy, cozy, healthy, or under budget.
          I search menus, check allergens, preview your cart, and wait for your "yes" before ordering.
        </p>
      </div>
    </div>
    """,
    unsafe_allow_html=True,
)

# --------------------------------------------------
# 7. Quick Mood / Intent Chips (feed directly into Chat)
# --------------------------------------------------

quick_prompts = [
    ("😊 Happy", "I'm feeling happy! Suggest a fun meal under my budget."),
    ("☕ Cozy", "I'm in a cozy mood, suggest something warm and comforting."),
    ("🌶️ Spicy", "Order something spicy under ₹300 that arrives in 30 minutes."),
    ("🌿 Healthy", "Show me healthy meal options matching my diet."),
    ("🍰 Sweet", "Find a highly rated dessert near me."),
    ("📦 Track Order", "Track my latest order status."),
]

q_cols = st.columns(len(quick_prompts))
for col, (label, prompt_text) in zip(q_cols, quick_prompts):
    with col:
        if st.button(label, key=f"qp_{label}", use_container_width=True):
            st.session_state.pending_prompt = prompt_text
            st.rerun()

# --------------------------------------------------
# 8. Main Workspace: Genie Chat (Left) + Live Cart & Tool Calls (Right)
# --------------------------------------------------

chat_column, side_column = st.columns([2.1, 1], gap="medium")

with chat_column:
    st.markdown(
        """
        <div class="tg-panel-title">
          <span>💬 Chat with Genie</span>
          <span class="tg-chip-mint">● MCP Ready</span>
        </div>
        """,
        unsafe_allow_html=True,
    )

    if not st.session_state.messages:
        st.markdown(
            f"""
            <div class="tg-welcome">
              <div class="tg-welcome-script">You got this! ✨</div>
              <div style="font-size:0.88rem;color:#4A1220;margin-top:0.25rem;line-height:1.45;">
                Try saying: <b>"Order something spicy under ₹300 that arrives in 30 minutes, no peanuts"</b>
                or pick a mood chip above. I will respect your <b>{html.escape(st.session_state.diet)}</b> profile
                in <b>{html.escape(st.session_state.city)}</b> and always ask for confirmation before placing an order.
              </div>
            </div>
            """,
            unsafe_allow_html=True,
        )

    for message in st.session_state.messages:
        with st.chat_message(message["role"]):
            st.markdown(message["content"])

    typed_input = st.chat_input(
        "Ask Genie to find restaurants, explore menus, edit your cart, or place an order..."
    )

    active_input = typed_input or st.session_state.pending_prompt
    if active_input:
        st.session_state.pending_prompt = None
        st.session_state.messages.append({"role": "user", "content": active_input})

        with st.chat_message("user"):
            st.markdown(active_input)

        try:
            # Create or retrieve the authenticated user.
            ensure_user_token()

            with st.chat_message("assistant"):
                with st.spinner("Genie is thinking..."):

                    reply, new_tool_logs = process_ui_message(
                        active_input
                    )

                st.markdown(reply)

            # Save the assistant response.
            st.session_state.messages.append({
                "role": "assistant",
                "content": reply
            })

            # Save actual MCP tool calls.
            for log in new_tool_logs:
                st.session_state.tool_logs.append({
                    "tool": log["tool"],
                    "detail": (
                        f"Completed in "
                        f"{log['duration_seconds']} seconds"
                    )
                })

            # Reflect the actual preview state.
            st.session_state.confirmation_id = (
                st.session_state.order_state[
                    "pending_confirmation_id"
                ]
            )

            # Capture the actual order ID from the agent response.
            order_match = re.search(
                r"\*\*Order ID:\*\*\s*([a-fA-F0-9-]+)",
                reply
            )

            if order_match:
                st.session_state.current_order_id = (
                    order_match.group(1)
                )

        except Exception as error:
            error_message = (
                f"Sorry, something went wrong: {str(error)}"
            )

            st.session_state.messages.append({
                "role": "assistant",
                "content": error_message
            })

            st.error(error_message)

        st.rerun()
        st.session_state.messages.append({"role": "assistant", "content": reply})

        with st.chat_message("assistant"):
            st.info(reply)
        st.rerun()

with side_column:
    # Live Cart Panel
    st.markdown(
        f"""
        <div class="tg-panel">
          <div class="tg-panel-title">
            <span>🛍️ Live Cart</span>
            <span class="tg-chip-peach">{cart_count} items</span>
          </div>
        """,
        unsafe_allow_html=True,
    )

    if st.session_state.cart:
        for item in st.session_state.cart:
            line_total = item["price"] * item["quantity"]
            st.markdown(
                f"""
                <div class="tg-cart-row">
                  <span><b>{html.escape(item['name'])}</b> × {item['quantity']}</span>
                  <span><b>₹{line_total}</b></span>
                </div>
                """,
                unsafe_allow_html=True,
            )
        st.markdown(
            f"""
            <div class="tg-cart-row" style="border-top:1.5px solid #EFE3D6;border-bottom:none;margin-top:0.35rem;padding-top:0.55rem;">
              <span style="font-weight:800;">Total</span>
              <span style="font-weight:800;color:#7B1D36;">₹{cart_total}</span>
            </div>
            """,
            unsafe_allow_html=True,
        )
        if st.session_state.confirmation_id:
            st.success(
                f"Preview ready (`{st.session_state.confirmation_id}`). "
                'Reply **"yes"** in chat to place the order.'
            )
    else:
        st.markdown(
            '<div style="font-size:0.82rem;color:#76605A;padding:0.4rem 0;">Your cart is empty. Ask Genie to add dishes for you!</div>',
            unsafe_allow_html=True,
        )
    st.markdown("</div>", unsafe_allow_html=True)

    # Order Status Panel (visible when an order exists)
    if st.session_state.order_status:
        stages_html = "".join(
            f'<span class="tg-stage {"tg-stage-active" if s == st.session_state.order_status else ""}">{s}</span>'
            for s in ORDER_STAGES
        )
        st.markdown(
            f"""
            <div class="tg-panel">
              <div class="tg-panel-title">
                <span>🛵 Order Lifecycle</span>
                <span class="tg-chip-mint">{html.escape(st.session_state.order_status)}</span>
              </div>
              <div class="tg-lifecycle">{stages_html}</div>
            </div>
            """,
            unsafe_allow_html=True,
        )

    # Visible MCP Tool-Call Trace Panel
    st.markdown(
        f"""
        <div class="tg-panel">
          <div class="tg-panel-title">
            <span>🛠️ Tool-Call Trace</span>
            <span class="tg-chip-mint">{len(st.session_state.tool_logs)} calls</span>
          </div>
        """,
        unsafe_allow_html=True,
    )

    if st.session_state.tool_logs:
        for log in reversed(st.session_state.tool_logs[-10:]):
            if isinstance(log, dict):
                name = html.escape(str(log.get("tool", "tool")))
                detail = html.escape(str(log.get("detail", "")))
                st.markdown(
                    f'<div class="tg-tool-row">✓ <span class="tg-tool-name">{name}</span> {detail}</div>',
                    unsafe_allow_html=True,
                )
            else:
                st.markdown(
                    f'<div class="tg-tool-row">✓ {html.escape(str(log))}</div>',
                    unsafe_allow_html=True,
                )
    else:
        st.markdown(
            """
            <div style="font-size:0.79rem;color:#76605A;line-height:1.45;">
              MCP calls (<code>search_restaurants</code>,<code>get_restaurant_menu</code>,
              <code>add_to_cart</code>, <code>preview_order</code>,
              <code>place_order</code>, <code>track_order</code>) will appear here live.
            </div>
            """,
            unsafe_allow_html=True,
        )
    st.markdown("</div>", unsafe_allow_html=True)

# --------------------------------------------------
# 9. Fixed Burgundy Bottom Status Bar
# --------------------------------------------------

st.markdown(
    f"""
    <div class="tg-bottom-bar">
      <div class="tg-bottom-script">Yum!</div>
      <div class="tg-bottom-mid">
        <span>📍 {html.escape(st.session_state.city)}</span>
        <span>🛡️ {html.escape(st.session_state.diet.upper())}</span>
        <span class="tg-bottom-pill">🛍️ {cart_count} items · ₹{cart_total}</span>
        <span>🛠️ {len(st.session_state.tool_logs)} tool calls</span>
      </div>
      <div class="tg-bottom-script">Let's eat!</div>
    </div>
    """,
    unsafe_allow_html=True,
)
