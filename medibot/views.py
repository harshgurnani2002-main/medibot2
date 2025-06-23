import os
import json
from django.http import JsonResponse
from django.shortcuts import render
from django.conf import settings
from django.views.decorators.csrf import csrf_exempt

from langchain_huggingface import HuggingFaceEndpoint
from langchain_core.prompts import PromptTemplate
from langchain.chains import RetrievalQA
from langchain_huggingface import HuggingFaceEmbeddings
from langchain_community.vectorstores import FAISS

# Step 1: Setup LLM
HF_TOKEN = ""
HUGGINGFACE_REPO_ID = "mistralai/Mistral-7B-Instruct-v0.3"


def load_llm():
    llm = HuggingFaceEndpoint(
        repo_id=HUGGINGFACE_REPO_ID,
        temperature=0.5,
        model_kwargs={"token": HF_TOKEN, "max_length": "512"}
    )
    return llm


# Step 2: Load FAISS Vector Store
DB_FAISS_PATH = os.path.join(settings.BASE_DIR, 'medibot', 'vectorstore', 'db_faiss')

embedding_model = HuggingFaceEmbeddings(model_name="sentence-transformers/all-MiniLM-L6-v2")

try:
    if not os.path.exists(DB_FAISS_PATH):
        os.makedirs(DB_FAISS_PATH)

    db = FAISS.load_local(DB_FAISS_PATH, embedding_model, allow_dangerous_deserialization=True)
    print("Vector store loaded successfully!")
except Exception as e:
    print(f"Failed to load FAISS database: {e}")
    db = None

# Step 3: Custom Prompt Template
CUSTOM_PROMPT_TEMPLATE = """
Use the pieces of information provided in the context to answer user's question.
If you don't know the answer, just say that you don't know, don't try to make up an answer.
Don't provide anything out of the given context.



Context: {context}
Question: {question}

Start the answer directly. No small talk please.
"""


def set_custom_prompt():
    prompt = PromptTemplate(
        template=CUSTOM_PROMPT_TEMPLATE,
        input_variables=["context", "question"]
    )
    return prompt


# Step 4: Setup RetrievalQA Chain
if db:
    qa_chain = RetrievalQA.from_chain_type(
        llm=load_llm(),
        chain_type="stuff",
        retriever=db.as_retriever(search_kwargs={'k': 3}),
        return_source_documents=True,
        chain_type_kwargs={'prompt': set_custom_prompt()}
    )
else:
    qa_chain = None


# Step 5: Chat View
@csrf_exempt
def chatbot_view(request):
    if request.method == 'POST':
        try:
            # Debugging: Log the incoming request data
            print("Received POST request:", request.body)

            data = json.loads(request.body)
            user_query = data.get('msg')

            # Check if the user query is empty
            if not user_query:
                return JsonResponse({'error': 'Empty input. Please type a message.'}, status=400)

            # Debugging: Log the user query
            print("User query:", user_query)

            # Check if the QA chain is available
            if not qa_chain:
                print("Error: QA chain is not initialized.")  # Log QA chain issue
                return JsonResponse({'error': 'Chatbot is not properly configured. FAISS or LLM is missing.'}, status=500)

            # Get chatbot response using RetrievalQA
            response = qa_chain.invoke({'query': user_query})
            print("Response from QA chain:", response)  # Log the response from the QA chain

            result = response.get("result", "Sorry, I couldn't process that.")
            sources = response.get("source_documents", [])
            source_texts = [source.page_content for source in sources]

            # Return the result and sources to the user
            return JsonResponse({
                'result': result,
                'sources': source_texts
            })

        except json.JSONDecodeError as e:
            print("JSON Decode Error:", e)  # Log the specific error
            return JsonResponse({'error': 'Invalid JSON format.'}, status=400)
        except Exception as e:
            print(f"Error in chatbot view: {e}")  # Log the error
            return JsonResponse({'error': f"An error occurred: {str(e)}"}, status=500)

    return render(request, 'chatbot/chat.html')
