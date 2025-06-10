from flask import Flask, request, jsonify
from query_doc_v3 import search_documents_for_query, generate_download_link, recognize_from_microphone  # Import functions from main.py
from flask_cors import CORS


app = Flask(__name__)
CORS(app)  


@app.route("/search", methods=["POST"])
def search():
    data = request.json
    user_query = data.get("query")

    if not user_query:
        return jsonify({"error": "Query parameter is required"}), 400

    try:
        matching_files = search_documents_for_query(user_query)

        results = []
        for file_name in matching_files:
            download_link = generate_download_link(file_name)
            results.append({
                "file_name": file_name,
                "download_link": download_link
            })

        return jsonify({"matching_files": results})

    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/speech-to-text", methods=["GET"])
def speech_to_text():
    text = recognize_from_microphone()
    return jsonify({"text": text})

if __name__ == "__main__":
    app.run(debug=True, port=8010)