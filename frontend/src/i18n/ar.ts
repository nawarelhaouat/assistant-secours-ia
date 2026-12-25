import type { Texts } from "./fr";

export const ar: Texts = {
  appName: "مساعد الإسعافات الذكي",

  nav: { label: "التنقل الرئيسي", conversation: "المحادثة", history: "السجل", settings: "الإعدادات" },
  theme: { light: "فاتح", dark: "داكن", toLight: "التبديل إلى الوضع الفاتح", toDark: "التبديل إلى الوضع الداكن" },
  interfaceLanguage: "لغة الواجهة",

  newConversation: "محادثة جديدة",
  emergency: { label: "أرقام الطوارئ في المغرب", samu: "الإسعاف", civilProtection: "الوقاية المدنية" },

  welcome: {
    title: ["صف", "الحالة", "واعرف", "الخطوات الصحيحة"],
    subtitle: "اكتب بالفرنسية أو الإنجليزية أو العربية أو الدارجة.",
    examples: "أمثلة على حالات",
  },
  examples: [
    { label: "نزيف", text: "ذراعه تنزف بشدة، وهو واعٍ ويتحدث معي." },
    { label: "لا يتنفس", text: "سقط أبي، لا يستجيب ولا يتنفس." },
    { label: "اختناق", text: "ابتلع ابني شيئاً ولا يستطيع الكلام ولا السعال." },
    { label: "حرق", text: "أحرقت ابنتي يدها بالماء المغلي." },
  ],

  composer: {
    describe: "صف الحالة…",
    answer: "أجب عن السؤال أعلاه…",
    describeLabel: "وصف الحالة",
    answerLabel: "جوابك",
    messageLanguage: "لغة الرسالة",
    auto: "كشف تلقائي",
    send: "إرسال",
    disclaimer: "حالة طوارئ حقيقية: اتصل بالإسعاف أولاً. نموذج أكاديمي أولي (ENSA) غير مصادق عليه طبياً.",
  },

  chat: {
    combined: "أُرسل مع وصفك السابق",
    loading: "جارٍ التحليل (حوالي 25 ثانية على المعالج)…",
    interrupted: "توقف التحليل قبل وصول الجواب.",
    retry: "إعادة المحاولة",
    copy: "نسخ الجواب",
    copied: "تم نسخ الجواب",
    errors: {
      unreachable: "تعذر الاتصال بواجهة API. هل هي قيد التشغيل؟",
      rejected: "رفضت واجهة API الطلب.",
      unexpected: "خطأ غير متوقع.",
    },
  },

  answer: {
    protocol: "البروتوكول",
    source: "المصدر",
    sheet: "بطاقة",
    page: "ص.",
    passages: "المقاطع المعتمدة",
    score: "الدرجة",
    unavailable: "قاعدة البروتوكولات غير متاحة حالياً (Qdrant أو نموذج التضمين).",
    notFound: "لا توجد بطاقة بروتوكول لهذه الحالة.",
  },
  status: {
    classified: "تم تحديد الحالة",
    clarification_required: "يلزم توضيح",
    out_of_scope: "خارج النطاق",
    technical_failure: "خطأ تقني",
  },
  emergencyType: {
    cardiac_arrest: "سكتة قلبية محتملة",
    choking: "اختناق محتمل",
    external_bleeding: "نزيف محتمل",
    burn: "حرق محتمل",
    unconsciousness: "فقدان وعي محتمل",
    suspected_stroke: "سكتة دماغية محتملة",
    out_of_scope: "حالة غير مشمولة",
    undetermined: "حالة غير محددة",
  },

  history: {
    title: "السجل",
    subtitle: "محفوظ في هذا التبويب، ويُمحى عند إغلاقه.",
    clear: "محو الكل",
    cancel: "إلغاء",
    confirm: "تأكيد",
    remove: "حذف المحادثة",
    pending: "جارٍ التحليل",
    today: "اليوم",
    empty: "لا توجد محادثات",
    emptyHint: "ستظهر محادثاتك هنا ما دام هذا التبويب مفتوحاً.",
    start: "ابدأ",
  },

  credits: {
    title: ["مشروع", "من", "", "تصميم وإنجاز"],
    role: "هندسة الإعلاميات والبرمجيات",
    foot: "نموذج أكاديمي أولي، ENSA",
  },
};
