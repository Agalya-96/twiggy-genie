# 🧞 Twiggy Genie – AI-Powered Food Ordering Assistant

**Order food through natural language conversations with an AI assistant.**

Twiggy Genie is an AI-powered food ordering application that helps users discover restaurants, explore menus, manage carts, and place orders using conversational AI. It combines a FastAPI backend, Google Gemini, and the Model Context Protocol (MCP) to connect AI-powered conversations with food-ordering tools.

## ✨ Features

- **AI Food Assistant:** Interact with Genie using natural language.
- **Restaurant Discovery:** Find restaurants based on city and food preferences.
- **Menu Exploration:** Browse available dishes and their details.
- **Personalized Recommendations:** Consider dietary preferences, allergens, and budget.
- **Smart Cart Management:** Add items and review cart contents.
- **Order Preview:** Review order details before placing an order.
- **Order Confirmation:** Require explicit confirmation before placing an order.
- **High-Value Order Protection:** Additional confirmation for orders above ₹2,000.
- **Order Tracking:** Track order status and delivery progress.
- **MCP Integration:** Expose food-ordering capabilities through MCP tools.

## 🛠️ Tech Stack

| Technology | Purpose |
|---|---|
| Python 3.12 | Core programming language |
| FastAPI | Backend REST API |
| Google Gemini | Conversational AI |
| Model Context Protocol (MCP) | AI-to-tool communication |
| HTML, CSS, JavaScript | Frontend |
| Pydantic | Data validation |
| Uvicorn | ASGI server |
| JSON / CSV | Dataset storage |

## 🏗️ Architecture

```text
              User
               |
               v
       HTML / CSS / JavaScript
               |
               v
          FastAPI Backend
               |
          Gemini AI Agent
               |
               v
           MCP Client
               |
               v
           MCP Server
               |
       Food Ordering Tools
               |
       -------------------
       |        |        |
   Restaurants Dishes  Orders
```

The application uses MCP to connect the AI agent with food-ordering tools. This allows the assistant to retrieve restaurant and menu information and perform cart and order operations through structured tool calls.

## 📂 Project Structure

```text
twiggy-genie/
│
├── app/
│   ├── main.py
│   ├── mcp_server.py
│   ├── gemini_mcp_agent.py
│   ├── data_loader.py
│   └── ...
│
├── dataset/
│   ├── restaurants.csv
│   ├── restaurants.json
│   ├── dishes.csv
│   ├── dishes.json
│   └── intents.json
│
├── static/
│   └── frontend files
│
├── Dockerfile
├── requirements.txt
├── eval_report.json
└── README.md
```

## ⚙️ Installation and Setup

### 1. Clone the repository

```bash
git clone https://github.com/Agalya-96/twiggy-genie.git
cd twiggy-genie
```

### 2. Create a virtual environment

```bash
python3 -m venv .venv
```

Activate it on macOS / Linux:

```bash
source .venv/bin/activate
```

On Windows:

```bash
.venv\Scripts\activate
```

### 3. Install dependencies

```bash
pip install -r requirements.txt
```

### 4. Configure environment variables

Create a `.env` file in the project root:

```env
GEMINI_API_KEY=your_gemini_api_key
```

Add any other environment variables required by your application configuration.

**Important:** Never commit API keys or secret credentials to GitHub.

### 5. Start the FastAPI backend

```bash
uvicorn app.main:app --reload --port 8000
```

API documentation:

```text
http://127.0.0.1:8000/docs
```

### 6. Start the MCP server

Open another terminal, activate the virtual environment, and run:

```bash
uvicorn app.mcp_server:app --reload --port 8001
```

### 7. Open the frontend

Open the HTML frontend from the `static/` directory in your browser, or serve the static files using your preferred local web server.

Make sure the frontend API URL points to your running FastAPI backend.

## 🔧 Core MCP Capabilities

The MCP server provides tools for food-ordering operations, including:

- `search_restaurants` – Discover restaurants.
- `search_dishes` – Search for dishes.
- `get_menu` – Retrieve restaurant menus.
- `add_to_cart` – Add dishes to the cart.
- `view_cart` – View cart contents.
- `preview_order` – Review an order before confirmation.
- `place_order` – Place a confirmed order.
- `track_order` – Track an existing order.
- `cancel_order` – Cancel an order.

## 🛡️ Safety and Validation

Twiggy Genie incorporates application-level checks to make food ordering safer:

- Dietary preference validation.
- Allergen filtering.
- Budget validation.
- Restaurant availability checks.
- Order preview before placement.
- Explicit user confirmation.
- Additional confirmation for high-value orders.

These checks help ensure that important ordering rules are enforced by the application and not solely by the AI prompt.

## 🧪 Evaluation

The repository includes `eval_report.json`, which contains evaluation results for the project.

The evaluation suite is intended to assess conversational food-ordering scenarios, tool usage, and application guardrails.

