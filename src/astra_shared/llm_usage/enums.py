from enum import IntEnum, StrEnum


class Service(StrEnum):
    ASTRA = "astra"
    ASTRA_APP = "astra_app"
    ASTRA_PAYMENT = "astra_payment"


class Channel(StrEnum):
    TELEGRAM = "telegram"
    MAX = "max"
    VK = "vk"
    HTTP = "http"
    WEB = "web"


class Engine(StrEnum):
    LANGGRAPH = "langgraph"
    V3 = "v3"


class Provider(StrEnum):
    POLZA = "polza"
    OPENROUTER = "openrouter"


class RequestType(StrEnum):
    CHAT = "chat"
    EMBEDDING = "embedding"
    AUDIO = "audio"
    IMAGE = "image"


class AttemptReason(StrEnum):
    INITIAL = "initial"
    RETRY = "retry"
    PROVIDER_FALLBACK = "provider_fallback"
    MODEL_FALLBACK = "model_fallback"
    REGENERATION = "regeneration"


class Status(StrEnum):
    PENDING = "pending"
    SUCCESS = "success"
    ERROR = "error"
    TIMEOUT = "timeout"
    CANCELLED = "cancelled"


class BillingStatus(StrEnum):
    UNKNOWN = "unknown"
    CHARGED = "charged"
    NOT_CHARGED = "not_charged"
    REFUNDED = "refunded"


class BillingSource(StrEnum):
    RESPONSE = "response"
    PROVIDER_HISTORY = "provider_history"


class Currency(StrEnum):
    RUB = "RUB"
    USD = "USD"


class Feature(IntEnum):
    UNKNOWN = 0
    CHAT = 1
    ONBOARDING = 2
    TAROT = 3
    MEMORY = 4
    PHOTO = 5
    VOICE = 6
    NOTIFICATION = 7
    REACTIVATION = 8
    PAYMENT_OFFER = 9
    USER_PROFILE = 10
    DREAM = 11
    NATAL_CHART = 12
    FUTURE = 13
    FUNNEL = 14
    ASTROCARTOGRAPHY = 15


class Action(IntEnum):
    UNKNOWN = 0
    GENERATE = 1
    SUMMARIZE = 2
    PROFILE_REVIEW = 3
    INTERPRET = 4
    EXTRACT = 5
    EMBEDDING = 6
    ANALYZE = 7
    REEXAMINE = 8
    TRANSCRIBE = 9
    DETECT_GENDER = 10
    GENERATE_IMAGE = 11
    GENERATE_PARTNER = 12
    GENERATE_PORTRAIT = 13
    CONVERSATION_GENERATION = 14
    VALIDATE = 15
    QUICK_REPLIES = 16
