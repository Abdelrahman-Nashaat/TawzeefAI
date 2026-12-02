"use strict";

(() => {
  const translations = {
    "عن المنصة": "About the platform",
    "مساحة عمل للتوظيف": "Recruitment workspace",
    "كل خطوة توظيف،": "Every step in recruitment,",
    "بوضوح أكبر.": "with greater clarity.",
    "مساحة تجمع رحلة المرشح، أسئلة الموارد البشرية، ومتابعة التوظيف في مكان واحد.": "One workspace for the candidate journey, HR questions, and recruitment tracking.",
    "الإنسان في قلب كل قرار.": "People at the center of every decision.",
    "مشروع تخرج · نسخة محلية": "Capstone project · local demo",
    "أهلًا بك": "Welcome",
    "01 / الدخول": "01 / Sign in",
    "حسابك في توظيف": "Your TawzeefAI account",
    "خلّينا نبدأ.": "Let’s get started.",
    "سجّل الدخول للوصول إلى مساحة العمل الخاصة بك.": "Sign in to access your workspace.",
    "اسم المستخدم": "Username",
    "أدخل اسم المستخدم": "Enter your username",
    "كلمة المرور": "Password",
    "أدخل كلمة المرور": "Enter your password",
    "تسجيل الدخول": "Sign in",
    "بياناتك مسؤولية كبيرة. يتم عرض المحتوى حسب صلاحيات حسابك.": "Your data matters. Content is shown according to your account permissions.",
    "تجربة تطوير محلية": "Local development demo",
    "مساحة العمل": "Workspace",
    "التنقل الرئيسي": "Main navigation",
    "نظرة عامة": "Overview",
    "رحلة أفضل تبدأ بخطوة واضحة.": "A better journey starts with a clear next step.",
    "نسخة محلية قيد التطوير": "Local demo in development",
    "تسجيل الخروج": "Sign out",
    "أهلًا،": "Hello,",
    "مرشح": "Candidate",
    "موظف": "Employee",
    "الموارد البشرية": "Human Resources",
    "تابع رحلة التقديم الخاصة بك من مكان واحد.": "Track your applications in one place.",
    "هنا ستتمكن من متابعة طلباتك واستكشاف الفرص المتاحة.": "Track your applications and explore available opportunities here.",
    "مساحة مخصصة للإجابة عن أسئلتك المتعلقة بالعمل.": "A workspace for questions about your workplace.",
    "ستجد هنا طريقًا أوضح للوصول إلى معلومات وسياسات الموارد البشرية.": "Find a clearer path to HR information and policies.",
    "تابع عملية التوظيف واتخذ قراراتك بصورة أوضح.": "Track recruitment and make better-informed decisions.",
    "ستتمكن من مراجعة المرشحين ومتابعة مراحل التوظيف من مكان واحد.": "Review candidates and track recruitment stages in one place.",
    "مساحة عملك": "Your workspace",
    "كل ما تحتاجه، في مكان واحد.": "Everything you need, in one place.",
    "الوظائف والطلبات": "Jobs and applications",
    "النتائج المعروضة تأتي من الخادم.": "Results shown here come from the server.",
    "بيانات مساحة العمل": "Workspace data",
    "الوظائف المتاحة": "Open positions",
    "إضافة وظيفة": "Add a job",
    "المسمى الوظيفي": "Job title",
    "مكان العمل": "Location",
    "المهارات المطلوبة": "Required skills",
    "المهارات المفضلة": "Preferred skills",
    "المسؤوليات": "Responsibilities",
    "حفظ الوظيفة": "Save job",
    "طلبات المرشحين": "Candidate applications",
    "عرض التفاصيل": "View details",
    "تقديم طلب": "Apply",
    "رفع السيرة الذاتية": "Upload résumé",
    "إرسال الطلب": "Submit application",
    "المعرفة والسياسات": "Knowledge and policies",
    "اسأل عن معلومات العمل": "Ask about workplace information",
    "البحث متاح في المستندات التجريبية المسموح بها لحسابك. تحقّق من المصادر؛ قد لا يفهم البحث بعض الصياغات أو الأسئلة العربية.": "Search is limited to sample documents available to your account. Check the sources; some phrasing may not be understood.",
    "سؤالك": "Your question",
    "اكتب سؤالك هنا": "Type your question here",
    "البحث عن إجابة": "Find an answer",
    "الإجابة": "Answer",
    "المصادر": "Sources",
    "المتابعة": "Tracking",
    "المقابلات والمؤشرات": "Interviews and metrics",
    "مقابلاتي": "My interviews",
    "المقابلات": "Interviews",
    "ما هو قادم": "Coming next",
    "مساحتك، خطوة بخطوة": "Your workspace, one step at a time",
    "تظهر البيانات هنا عند تفعيل وظائفها.": "Data will appear here when these features are enabled.",
    "هذه نسخة محلية تجريبية. راجع المصادر ونتائج الفحص، والقرار النهائي بيد المراجع البشري.": "This is a local demo. Review sources and screening results; the final decision belongs to a human reviewer.",
    "نسخة محلية": "Local demo",
    "قيد التطوير": "In development",
    "تم التقديم": "Submitted",
    "المرحلة التالية": "Next stage",
    "عرض توظيف": "Offer",
    "مرفوض": "Rejected",
    "تم التوظيف": "Hired",
    "لا توجد وظائف متاحة حاليًا.": "No open positions are available.",
    "لا توجد طلبات بعد.": "No applications yet.",
    "جاري تسجيل الدخول...": "Signing in…",
    "من فضلك أدخل اسم المستخدم وكلمة المرور.": "Enter your username and password.",
    "اسم المستخدم أو كلمة المرور غير صحيحة.": "The username or password is incorrect.",
    "تعذّر تسجيل الدخول الآن. حاول مرة أخرى.": "Could not sign in. Try again.",
    "تعذّر الاتصال بالخادم. تأكد من تشغيل التطبيق.": "Could not connect to the server. Check that the app is running.",
    "تعذّر تحديد صلاحية الحساب. يرجى المحاولة لاحقًا.": "Could not determine account permissions. Try again later.",
    "تعذّر تسجيل الخروج. تحقق من الاتصال وحاول مرة أخرى.": "Could not sign out. Check your connection and try again.",
    "انتهت الجلسة. سجل الدخول مرة أخرى.": "Your session expired. Sign in again.",
    "صيغة الملف غير مدعومة. ارفع PDF نصيًا أو DOCX.": "Unsupported file type. Upload a text-based PDF or DOCX file.",
    "الملف فارغ.": "The file is empty.",
    "حجم الملف أكبر من 5 ميجابايت.": "The file is larger than 5 MB.",
    "المستند يتجاوز الحد المسموح للمعالجة.": "The document exceeds the processing limit.",
    "الملفات المحمية بكلمة مرور غير مدعومة.": "Password-protected files are not supported.",
    "تعذّرت قراءة الملف. تأكد من أنه غير تالف.": "Could not read the file. Check that it is not corrupted.",
    "لم نجد نصًا في الملف؛ الملفات المصوّرة تحتاج OCR غير متاح حاليًا.": "No text was found. Scanned files require OCR, which is not currently available.",
    "ليس لديك صلاحية لهذا الإجراء.": "You are not authorized to perform this action.",
    "تعذّر تنفيذ الإجراء بسبب حالة الطلب أو تعارض الموعد. حدّث البيانات وتحقق منها.": "The action could not be completed because of the application status or a scheduling conflict. Refresh and review the details.",
    "تحقق من صحة البيانات المدخلة.": "Check the information you entered.",
    "تعذّر إتمام الطلب. حاول مرة أخرى.": "Could not complete the request. Try again.",
    "جاري تحميل الوظائف والطلبات...": "Loading jobs and applications…",
    "تعذّر قراءة بيانات الخادم.": "Could not read data from the server.",
    "تعذّر الاتصال بالخادم. حاول إعادة تحميل الصفحة.": "Could not connect to the server. Try reloading the page.",
    "لا توجد وظائف متاحة حاليًا.": "No open positions are available.",
    "النتائج المعروضة تأتي من الخادم.": "Results shown here come from the server.",
    "التقييم الموزون بالمراجعة البشرية": "Weighted assessment with human review",
    "الأدلة": "Evidence",
    "إضافة دليل": "Add evidence",
    "حفظ التقييم": "Save assessment",
    "مشاركة التقييم مع المرشح": "Share assessment with candidate",
    "تحديث معاينة التقييم": "Refresh assessment preview",
    "المهارات": "Skills",
    "الخبرة": "Experience",
    "التعليم": "Education",
    "المشاريع": "Projects",
    "اللغات": "Languages",
    "إضافة موعد متاح": "Add an available time slot",
    "تسجيل المقابلة محليًا": "Record interview locally",
    "بداية المقابلة": "Interview start",
    "نهاية المقابلة": "Interview end",
    "اسم المحاور": "Interviewer name",
  };

  const reverseTranslations = new Map(Object.entries(translations).map(([source, target]) => [target, source]));
  const textState = new WeakMap();
  const attributeState = new WeakMap();
  const appRoot = document.getElementById("app");
  let language = "ar";
  let observer;
  let applying = false;

  try {
    language = localStorage.getItem("tawzeefai-language") === "en" ? "en" : "ar";
  } catch {
    language = "ar";
  }

  function preserveWhitespace(value, translated) {
    const leading = value.match(/^\s*/)?.[0] || "";
    const trailing = value.match(/\s*$/)?.[0] || "";
    return `${leading}${translated}${trailing}`;
  }

  function translateTextNode(node) {
    if (node.parentElement?.closest("[data-i18n-skip]")) return;
    const current = node.nodeValue || "";
    const state = textState.get(node);
    const arabic = state && (current === state.english || current === state.arabic) ? state.arabic : current;
    const key = arabic.trim();
    const english = translations[key];
    const replacement = language === "en" && english ? preserveWhitespace(arabic, english) : arabic;
    textState.set(node, {arabic, english: english ? preserveWhitespace(arabic, english) : arabic});
    if (replacement !== current) node.nodeValue = replacement;
  }

  function translateAttribute(element, name) {
    if (element.closest?.("[data-i18n-skip]")) return;
    const current = element.getAttribute(name);
    if (current === null) return;
    let state = attributeState.get(element);
    if (!state) { state = {}; attributeState.set(element, state); }
    const previous = state[name];
    const arabic = previous && (current === previous.english || current === previous.arabic) ? previous.arabic : current;
    const english = translations[arabic.trim()];
    const replacement = language === "en" && english ? preserveWhitespace(arabic, english) : arabic;
    state[name] = {arabic, english: english ? preserveWhitespace(arabic, english) : arabic};
    if (replacement !== current) element.setAttribute(name, replacement);
  }

  function translateTree(root) {
    if (!root) return;
    if (root.nodeType === Node.TEXT_NODE) {
      translateTextNode(root);
      return;
    }
    const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
    const textNodes = [];
    while (walker.nextNode()) textNodes.push(walker.currentNode);
    for (const node of textNodes) translateTextNode(node);
    const elements = root.nodeType === Node.ELEMENT_NODE ? [root, ...root.querySelectorAll("*")] : [];
    for (const element of elements) {
      for (const name of ["placeholder", "title", "aria-label"]) translateAttribute(element, name);
    }
  }

  function updateLanguageMetadata() {
    document.documentElement.lang = language;
    document.documentElement.dir = language === "en" ? "ltr" : "rtl";
    document.body.dataset.language = language;
    const title = document.querySelector("title");
    if (title) {
      if (!title.dataset.arabicTitle) title.dataset.arabicTitle = title.textContent;
      title.textContent = language === "en" ? "TawzeefAI | Recruitment" : title.dataset.arabicTitle;
    }
    const description = document.querySelector('meta[name="description"]');
    if (description) {
      if (!description.dataset.arabicDescription) description.dataset.arabicDescription = description.content;
      description.content = language === "en" ? "A recruitment workspace for applications, workplace questions, and hiring operations." : description.dataset.arabicDescription;
    }
  }

  function ensureToggle() {
    let button = document.getElementById("language-toggle");
    if (!button) {
      button = document.createElement("button");
      button.id = "language-toggle";
      button.type = "button";
      button.dataset.i18nSkip = "true";
      button.addEventListener("click", () => {
        language = language === "en" ? "ar" : "en";
        try { localStorage.setItem("tawzeefai-language", language); } catch { /* Keep the current selection for this page. */ }
        updateLanguageMetadata();
        translateTree(document.body);
        updateToggle();
      });
      document.body.append(button);
    }
    updateToggle();
  }

  function updateToggle() {
    const button = document.getElementById("language-toggle");
    if (!button) return;
    button.textContent = language === "en" ? "العربية" : "English";
    button.setAttribute("aria-label", language === "en" ? "Switch to Arabic" : "Switch to English");
    button.setAttribute("title", language === "en" ? "Switch to Arabic" : "Switch to English");
  }

  function start() {
    updateLanguageMetadata();
    translateTree(document.body);
    ensureToggle();
    observer = new MutationObserver((records) => {
      if (applying) return;
      applying = true;
      for (const record of records) {
        if (record.type === "characterData") translateTextNode(record.target);
        if (record.type === "attributes") translateAttribute(record.target, record.attributeName);
        for (const node of record.addedNodes || []) translateTree(node);
      }
      applying = false;
      ensureToggle();
    });
    observer.observe(document.body, {childList: true, subtree: true, characterData: true, attributes: true,
      attributeFilter: ["placeholder", "title", "aria-label"]});
  }

  window.TawzeefAI18n = {
    get language() { return language; },
    translateTree,
    translate(value) { return language === "en" ? translations[value] || value : reverseTranslations.get(value) || value; },
  };
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", start, {once: true});
  else start();
})();
