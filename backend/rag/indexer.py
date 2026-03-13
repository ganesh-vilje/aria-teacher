"""RAG Indexer — embeds and stores knowledge documents in Pinecone."""
import json
import logging
import uuid
from typing import List, Dict
from openai import AsyncOpenAI
from config import settings

logger = logging.getLogger(__name__)
client = AsyncOpenAI(api_key=settings.OPENAI_API_KEY)

# Built-in science knowledge base for POC
SCIENCE_KNOWLEDGE = [
    {
        "topic": "mitochondria",
        "subject": "biology",
        "grade_level": "middle_school",
        "text": (
            "Mitochondria are double-membrane organelles found in eukaryotic cells. "
            "They are known as the powerhouse of the cell because they generate most of the cell's "
            "supply of ATP (adenosine triphosphate) through a process called cellular respiration. "
            "Mitochondria have their own DNA and ribosomes, suggesting they evolved from ancient bacteria "
            "through endosymbiosis. The inner membrane is folded into structures called cristae, which "
            "increase surface area for ATP production. Without mitochondria, cells cannot perform "
            "aerobic respiration and would lack energy for most cellular functions."
        ),
    },
    {
        "topic": "photosynthesis",
        "subject": "biology",
        "grade_level": "middle_school",
        "text": (
            "Photosynthesis is the process by which plants, algae, and some bacteria convert light energy "
            "into chemical energy stored in glucose. The overall equation is: "
            "6CO2 + 6H2O + light energy → C6H12O6 + 6O2. "
            "It occurs in two stages: the light-dependent reactions in the thylakoids produce ATP and NADPH, "
            "while the Calvin cycle in the stroma uses these to fix CO2 into glucose. "
            "Chlorophyll is the main pigment that absorbs light for photosynthesis."
        ),
    },
    {
        "topic": "newton's laws of motion",
        "subject": "physics",
        "grade_level": "middle_school",
        "text": (
            "Newton's three laws of motion describe the relationship between forces and motion. "
            "First Law (Inertia): An object at rest stays at rest, and an object in motion stays in motion "
            "unless acted upon by an external force. "
            "Second Law: Force equals mass times acceleration (F = ma). "
            "Third Law: For every action, there is an equal and opposite reaction. "
            "These laws form the foundation of classical mechanics."
        ),
    },
    {
        "topic": "periodic table",
        "subject": "chemistry",
        "grade_level": "middle_school",
        "text": (
            "The periodic table organizes all known chemical elements by atomic number, electron configuration, "
            "and chemical properties. Elements are arranged in 18 groups (columns) and 7 periods (rows). "
            "Elements in the same group have similar chemical properties. "
            "Metals are on the left side, nonmetals on the right, and metalloids along the staircase. "
            "The periodic table was developed by Dmitri Mendeleev in 1869."
        ),
    },
    {
        "topic": "dna and genetics",
        "subject": "biology",
        "grade_level": "high_school",
        "text": (
            "DNA (deoxyribonucleic acid) is the molecule that carries genetic information in living organisms. "
            "It is a double helix made of nucleotides, each containing a sugar, phosphate, and one of four bases: "
            "adenine (A), thymine (T), guanine (G), and cytosine (C). "
            "Base pairing rules: A pairs with T, G pairs with C. "
            "Genes are segments of DNA that encode proteins. "
            "DNA replication, transcription (DNA → RNA), and translation (RNA → protein) are the central dogma of molecular biology."
        ),
    },
    {
        "topic": "acids and bases",
        "subject": "chemistry",
        "grade_level": "middle_school",
        "text": (
            "Acids are substances that donate hydrogen ions (H+) in solution, with pH less than 7. "
            "Bases are substances that accept H+ ions or donate OH- ions, with pH greater than 7. "
            "The pH scale ranges from 0 (most acidic) to 14 (most basic), with 7 being neutral. "
            "Common acids: hydrochloric acid (HCl), sulfuric acid (H2SO4), vinegar (acetic acid). "
            "Common bases: sodium hydroxide (NaOH), baking soda (NaHCO3), ammonia (NH3). "
            "Neutralization reaction: acid + base → salt + water."
        ),
    },
    {
        "topic": "cell structure",
        "subject": "biology",
        "grade_level": "middle_school",
        "text": (
            "Cells are the basic unit of life. Prokaryotic cells (bacteria) lack a nucleus; "
            "eukaryotic cells (animals, plants, fungi) have a membrane-bound nucleus. "
            "Key organelles: Nucleus (contains DNA), Mitochondria (energy production), "
            "Ribosomes (protein synthesis), Endoplasmic reticulum (transport), "
            "Golgi apparatus (packaging and secretion), Cell membrane (selective barrier). "
            "Plant cells also have: Cell wall (support), Chloroplasts (photosynthesis), Central vacuole (storage)."
        ),
    },
    {
        "topic": "gravity and forces",
        "subject": "physics",
        "grade_level": "middle_school",
        "text": (
            "Gravity is a fundamental force of attraction between objects with mass. "
            "On Earth, gravity accelerates objects at 9.8 m/s². "
            "Weight = mass × gravitational acceleration (W = mg). "
            "Gravity keeps planets in orbit around the sun and causes tides. "
            "Other fundamental forces: electromagnetic force, strong nuclear force, weak nuclear force. "
            "Friction is a contact force that opposes motion between surfaces."
        ),
    },
]


async def get_embedding(text: str) -> List[float]:
    """Get OpenAI embedding for text."""
    response = await client.embeddings.create(
        model="text-embedding-3-small",
        input=text,
    )
    return response.data[0].embedding


async def index_knowledge_base(pinecone_index=None):
    """Embed and upsert all knowledge documents into Pinecone."""
    if pinecone_index is None:
        logger.warning("No Pinecone index provided, skipping indexing.")
        return

    vectors = []
    for item in SCIENCE_KNOWLEDGE:
        try:
            embedding = await get_embedding(item["text"])
            vector_id = str(uuid.uuid4())
            vectors.append({
                "id": vector_id,
                "values": embedding,
                "metadata": {
                    "topic": item["topic"],
                    "subject": item["subject"],
                    "grade_level": item["grade_level"],
                    "text": item["text"][:1000],
                }
            })
            logger.info(f"Indexed: {item['topic']}")
        except Exception as e:
            logger.error(f"Indexing error for {item['topic']}: {e}")

    if vectors:
        pinecone_index.upsert(vectors=vectors)
        logger.info(f"Upserted {len(vectors)} vectors to Pinecone.")
