import os
import streamlit as st
from dotenv import load_dotenv
from langchain_google_genai import ChatGoogleGenerativeAI, GoogleGenerativeAIEmbeddings
from langchain_chroma import Chroma
from langchain_core.tools import tool
from langchain_core.messages import HumanMessage, AIMessage, ToolMessage, SystemMessage
from tools import check_queue_status, book_token, reschedule_token

load_dotenv()
api_key = os.getenv("GEMINI_API_KEY")

st.set_page_config(page_title="QSmart AI Agent", page_icon="🤖", layout="centered")
st.title("QSmart — AI Queue Assistant")
st.caption("Multilingual GenAI Agent with RAG (ChromaDB) & Tool Calling")

if not api_key or "unga_actual" in api_key:
    st.error("Please set a valid GEMINI_API_KEY in your .env file.")
    st.stop()


@st.cache_resource
def load_retriever():
    with open("rules.txt", "r", encoding="utf-8") as f:
        text = f.read()
    chunks = [line.strip() for line in text.split("\n") if line.strip()]
    embeddings = GoogleGenerativeAIEmbeddings(
        model="models/gemini-embedding-001",
        google_api_key=api_key
    )
    vectorstore = Chroma.from_texts(chunks, embedding=embeddings)
    return vectorstore.as_retriever(search_kwargs={"k": 3})


@tool
def tool_check_queue_status() -> str:
    """Check current live queue status, waiting count, crowd-gating level, and average wait time."""
    return check_queue_status()


@tool
def tool_book_token(name: str, service: str = "General") -> str:
    """Book a new queue token for a visitor with their name and optional service type."""
    return book_token(name, service)


@tool
def tool_reschedule_token(token_id: str, delay_mins: int) -> str:
    """Reschedule an existing token by delaying it by 10 to 60 minutes."""
    return reschedule_token(token_id, delay_mins)


tools = [tool_check_queue_status, tool_book_token, tool_reschedule_token]
tool_map = {t.name: t for t in tools}

llm = ChatGoogleGenerativeAI(
    model="gemini-3.5-flash-lite",
    google_api_key=api_key,
    temperature=0.2
).bind_tools(tools)

retriever = load_retriever()

if "messages" not in st.session_state:
    st.session_state.messages = []

for msg in st.session_state.messages:
    with st.chat_message(msg["role"]):
        st.markdown(msg["content"])

if prompt := st.chat_input("Ask about queue rules, check status, book or reschedule a token..."):
    st.session_state.messages.append({"role": "user", "content": prompt})
    with st.chat_message("user"):
        st.markdown(prompt)

    docs = retriever.invoke(prompt)
    rag_context = "\n".join([d.page_content for d in docs])

    system_prompt = SystemMessage(
        content=(
            "You are the QSmart AI Queue Assistant. You help visitors in English, Tamil, or Tanglish "
            "(match the user's language). Use the tools whenever the user wants to check queue status, "
            "book a token, or reschedule a token. For rules/policies, rely strictly on this context:\n\n"
            f"{rag_context}\n\n"
            "Remember: QSmart is 24/7, no SMS alerts are sent (WhatsApp only), and no app installation is needed."
        )
    )

    convo = [system_prompt, HumanMessage(content=prompt)]
    with st.chat_message("assistant"):
        with st.spinner("Thinking..."):
            response = llm.invoke(convo)
            while response.tool_calls:
                convo.append(response)
                for tc in response.tool_calls:
                    result = tool_map[tc["name"]].invoke(tc["args"])
                    convo.append(ToolMessage(content=str(result), tool_call_id=tc["id"]))
                response = llm.invoke(convo)

            if isinstance(response.content, list):
                final_text = "".join(
                    block["text"]
                    for block in response.content
                    if isinstance(block, dict) and block.get("type") == "text"
                )
            else:
                final_text = str(response.content)

            st.markdown(final_text)

    st.session_state.messages.append({"role": "assistant", "content": final_text})