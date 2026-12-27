import type { Texts } from "./fr";

export const darija: Texts = {
  appName: "مساعد الإسعافات الذكي",

  nav: { label: "القائمة الرئيسية", conversation: "المحادثة", history: "اللي فات", settings: "الإعدادات" },
  theme: { light: "فاتح", dark: "مظلم", toLight: "دوز للوضع الفاتح", toDark: "دوز للوضع المظلم" },
  interfaceLanguage: "لغة التطبيق",

  newConversation: "محادثة جديدة",
  emergency: { label: "نمرات الطوارئ فالمغرب", samu: "السامو", civilProtection: "الوقاية المدنية" },

  welcome: {
    title: ["وصف لينا", "شنو واقع", "وعرف", "شنو خاصك دير"],
    subtitle: "كتب بالفرنسية، بالإنجليزية، بالعربية ولا بالدارجة.",
    examples: "أمثلة ديال الحالات",
  },
  examples: [
    { label: "كيسيل ليه الدم", text: "كيسيل ليه الدم بزاف من يدو، راه واعي وكيهضر معايا." },
    { label: "ما كيتنفسش", text: "با طاح، ما كيجاوبش وما كيتنفسش." },
    { label: "تخنق", text: "ولدي بلع شي حاجة وما قادرش يهضر ولا يكح." },
    { label: "تحرق", text: "بنتي تحرقات ليها يدها بالما سخون." },
  ],

  composer: {
    describe: "وصف لينا شنو واقع…",
    answer: "جاوب على السؤال اللي الفوق…",
    change: "وصف شنو تبدّل، ولا ستعمل البوطونات…",
    describeLabel: "وصف الحالة",
    answerLabel: "الجواب ديالك",
    messageLanguage: "لغة الميساج",
    auto: "كشف أوتوماتيكي",
    send: "صيفط",
    disclaimer: "إلا كانت حالة مستعجلة بصح: عيّط للإسعاف هو الأول. نموذج تجريبي ديال ENSA، ما مصادقش عليه طبياً.",
  },

  chat: {
    loading: "كنحللو الحالة (تقريبا 25 ثانية)…",
    interrupted: "التحليل تقطع قبل ما يوصل الجواب.",
    retry: "عاود جرب",
    copy: "كوبي الجواب",
    copied: "الجواب تكوبا",
    errors: {
      unreachable: "ما قدرناش نوصلو لـ API. واش خدامة؟",
      rejected: "الـ API رفضات الطلب.",
      expired: "الجلسة سالات. عاود وصف الحالة باش نكمّلو.",
      unexpected: "وقع مشكل ما كناش متوقعينو.",
    },
  },

  answer: {
    step: "المرحلة",
    how: "كيفاش ديرها",
    full: "شوف البطاقة كاملة",
    changed: "واش تبدّلات الحالة؟",
    quoted: "التعليمات منقولة كيفما هي من البطاقة، بالفرنسية.",
    source: "المصدر",
    sheet: "بطاقة",
    page: "ص.",
    passages: "المقاطع اللي تشافو",
    score: "النقطة",
    unavailable: "البطاقة الكاملة ما كايناش دابا (Qdrant ولا موديل embedding). المراحل باقين خدّامين.",
    notFound: "البطاقة الكاملة ما مفهرساش. المراحل باقين خدّامين.",
  },
  status: {
    classified: "عرفنا الحالة",
    clarification_required: "خصنا توضيح",
    out_of_scope: "ما داخلاش",
    technical_failure: "مشكل تقني",
    completed: "سالا التوجيه",
    unclear: "التوجيه حبس",
  },
  emergencyType: {
    cardiac_arrest: "يمكن القلب وقف",
    choking: "يمكن تخنق",
    external_bleeding: "يمكن نزيف",
    burn: "يمكن حرق",
    unconsciousness: "يمكن غاب على الوعي",
    suspected_stroke: "يمكن جلطة فالدماغ",
    out_of_scope: "حالة ما داخلاش معانا",
    undetermined: "حالة ما واضحاش",
  },

  history: {
    title: "المحادثات اللي فاتو",
    subtitle: "محفوظين فهاد الصفحة، وكيتمسحو ملي تسدها.",
    clear: "مسح كلشي",
    cancel: "لا، خليهم",
    confirm: "آه، مسح",
    remove: "مسح هاد المحادثة",
    pending: "كنحللو",
    today: "اليوم",
    empty: "ما كاين حتى محادثة",
    emptyHint: "المحادثات ديالك غادي يبانو هنا ما دام هاد الصفحة محلولة.",
    start: "بدا",
  },

  credits: {
    title: ["هاد", "المشروع", "", "من إنجاز"],
    role: "هندسة الإعلاميات والبرمجيات",
    foot: "نموذج تجريبي ديال ENSA",
  },
};
