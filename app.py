"""Gradio chat UI for Parity GPT."""

import gradio as gr
from engine.pipeline import initialize, run_query
from engine.memory import reset_state

# ── Startup ────────────────────────────────────────────────────────────────
print("Initializing Parity GPT...")
startup_msg = initialize()
print(startup_msg)


# ── Query handler ──────────────────────────────────────────────────────────
def chat(user_message: str, history: list[dict]) -> tuple[str, list[dict]]:
    if not user_message.strip():
        return "", history

    try:
        result = run_query(user_message)
        response = result["answer"]
        response += f"\n\n<details><summary>SQL ({result['row_count']} rows, {result['elapsed_sec']}s)</summary>\n\n```sql\n{result['sql']}\n```\n</details>"
    except Exception as e:
        response = f"Error: {e}"

    history.append({"role": "user", "content": user_message})
    history.append({"role": "assistant", "content": response})
    return "", history


def clear_memory(history: list[dict]) -> list[dict]:
    reset_state()
    history.append({"role": "assistant", "content": "Conversation memory cleared. Starting fresh."})
    return history


# ── UI layout ──────────────────────────────────────────────────────────────
with gr.Blocks(title="Parity GPT") as demo:
    gr.Markdown(
        "# Parity GPT\n"
        "Ask questions about Snapdeal vs Flipkart price parity in plain English.\n\n"
        f"_{startup_msg}_"
    )

    chatbot = gr.Chatbot(
        label="Parity GPT",
        height=520,
        render_markdown=True,
    )

    with gr.Row():
        msg_box = gr.Textbox(
            placeholder="e.g. Which KAM has the most sellers priced higher than Flipkart?",
            label="Your question",
            scale=8,
            lines=1,
        )
        send_btn = gr.Button("Send", variant="primary", scale=1)

    with gr.Row():
        clear_mem_btn = gr.Button("Clear memory", variant="secondary")
        clear_chat_btn = gr.ClearButton([msg_box, chatbot], value="Clear chat")

    example_questions = [
        "What is the average price difference between SD and Flipkart for mobiles?",
        "Which categories have the worst parity (SD more expensive than Flipkart)?",
        "Show me the top 10 products where Flipkart is cheapest vs us",
        "How many sellers managed by Rahul have parity issues?",
        "Which top sellers have the highest 30-day sales velocity?",
        "What is the distribution of parity gaps across categories?",
    ]
    gr.Examples(examples=example_questions, inputs=msg_box, label="Example questions")

    # Wire up events
    send_btn.click(chat, inputs=[msg_box, chatbot], outputs=[msg_box, chatbot])
    msg_box.submit(chat, inputs=[msg_box, chatbot], outputs=[msg_box, chatbot])
    clear_mem_btn.click(clear_memory, inputs=[chatbot], outputs=[chatbot])


if __name__ == "__main__":
    demo.launch(server_name="0.0.0.0", server_port=7860, share=False, theme=gr.themes.Soft())
