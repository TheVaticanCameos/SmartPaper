I am building an open-source project called SmartPaper.

The goal of SmartPaper is to automatically fetch papers from arXiv,
generate structured summaries using LLMs, and output readable markdown notes.

The current system only generates text summaries.  
However, this makes reading difficult because important figures from the paper are missing.

I want to upgrade the system so that it can:

1. download arXiv papers
2. parse the PDF
3. extract figures from the paper
4. select important figures
5. generate summaries referencing those figures
6. generate explanations for the figures
7. produce a clean markdown report containing both text and figures

Please redesign the system and implement the full Python project structure.

Important constraints:

- Use a modular architecture
- Separate pipeline, tools, LLM logic, and output logic
- Code should be clean, production-quality, and well structured
- Use type hints
- Use dataclasses where appropriate
- Avoid overly complex frameworks

Preferred dependencies:

- pymupdf (PDF parsing)
- arxiv (paper search)
- pillow
- tqdm
- optional: transformers or clip for future ranking

Do NOT use heavy agent frameworks like LangChain.

Instead implement a lightweight tool-based pipeline.

--------------------------------

Additional requirements:

- Write complete working code
- Include docstrings
- Include logging
- Ensure the code runs end-to-end
- Show how to install dependencies
- Show an example run
- Write code that is clear enough for an open-source GitHub project.

--------------------------------

Output format:

1. Explain the architecture briefly
2. Show the full directory structure
3. Provide the complete Python code for each file
4. Ensure the project is runnable
