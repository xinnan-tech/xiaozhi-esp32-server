[![Banners](../images/banner1.png)](https://github.com/xinnan-tech/xiaozhi-esp32-server)

<h1 align="center">الخادم الخلفي لـ Xiaozhi: xiaozhi-esp32-server</h1>

<p align="center">
يطوّر هذا المشروع أنظمة برمجية وعتادية للأجهزة الطرفية الذكية انطلاقًا من نظرية الذكاء التكافلي بين الإنسان والآلة وتقنياته<br/>ويقدّم الخادم الخلفي لمشروع العتاد الذكي مفتوح المصدر
<a href="https://github.com/78/xiaozhi-esp32">xiaozhi-esp32</a><br/>
مبني باستخدام Python وJava وVue وفق <a href="https://ccnphfhqs21z.feishu.cn/wiki/M0XiwldO9iJwHikpXD5cEx71nKh">بروتوكول اتصال Xiaozhi</a><br/>
يدعم بروتوكول MQTT+UDP وبروتوكول Websocket ونقطة وصول MCP والتعرف على بصمة الصوت وقاعدة المعرفة
</p>

<p align="center">
<a href="../FAQ.md">الأسئلة الشائعة</a>
· <a href="https://github.com/xinnan-tech/xiaozhi-esp32-server/issues">الإبلاغ عن مشكلة</a>
· <a href="../../README.md#%E9%83%A8%E7%BD%B2%E6%96%87%E6%A1%A3">وثائق النشر</a>
· <a href="https://github.com/xinnan-tech/xiaozhi-esp32-server/releases">ملاحظات الإصدار</a>
</p>

<p align="center">
  <a href="../../README.md"><img alt="简体中文版自述文件" src="https://img.shields.io/badge/简体中文-DFE0E5"></a>
  <a href="./README_en.md"><img alt="README in English" src="https://img.shields.io/badge/English-DFE0E5"></a>
  <a href="./README_vi.md"><img alt="Tiếng Việt" src="https://img.shields.io/badge/Tiếng Việt-DFE0E5"></a>
  <a href="./README_de.md"><img alt="Deutsch" src="https://img.shields.io/badge/Deutsch-DFE0E5"></a>
  <a href="./README_pt_BR.md"><img alt="Português (Brasil)" src="https://img.shields.io/badge/Português (Brasil)-DFE0E5"></a>
  <a href="./README_es.md"><img alt="Español" src="https://img.shields.io/badge/Español-DFE0E5"></a>
  <a href="./README_ar.md"><img alt="العربية" src="https://img.shields.io/badge/العربية-DBEDFA"></a>
  <a href="https://github.com/xinnan-tech/xiaozhi-esp32-server/releases">
    <img alt="GitHub Contributors" src="https://img.shields.io/github/v/release/xinnan-tech/xiaozhi-esp32-server?logo=docker" />
  </a>
  <a href="https://github.com/xinnan-tech/xiaozhi-esp32-server/blob/main/LICENSE">
    <img alt="GitHub pull requests" src="https://img.shields.io/badge/license-MIT-white?labelColor=black" />
  </a>
  <a href="https://github.com/xinnan-tech/xiaozhi-esp32-server">
    <img alt="stars" src="https://img.shields.io/github/stars/xinnan-tech/xiaozhi-esp32-server?color=ffcb47&labelColor=black" />
  </a>
</p>

<p align="center">
بقيادة فريق الأستاذ ليو سيوان (جامعة جنوب الصين للتكنولوجيا)
</br>
刘思源教授团队主导研发（华南理工大学）
</br>
<img src="../images/hnlg.jpg" alt="جامعة جنوب الصين للتكنولوجيا" width="50%">
</p>

---

## لمن هذا المشروع 👥

يحتاج هذا المشروع إلى عتاد ESP32 ليعمل. إذا كنت قد اشتريت عتادًا مبنيًا على ESP32 ونجحت في توصيله بالخادم الخلفي الذي نشره الأخ شيا (虾哥)، وتريد أن تبني خادمك الخلفي الخاص لـ `xiaozhi-esp32` بنفسك، فهذا المشروع يناسبك.

هل تريد أن ترى كيف يعمل؟ انقر على مقاطع الفيديو 🎥

<table>
  <tr>
    <td>
      <a href="https://www.bilibili.com/video/BV1FMFyejExX" target="_blank">
        <picture>
          <img alt="تجربة سرعة الاستجابة" src="../images/demo9.png" /></picture>
      </a>
    </td>
    <td>
      <a href="https://www.bilibili.com/video/BV1vchQzaEse" target="_blank">
        <picture>
          <img alt="سرّ السرعة" src="../images/demo6.png" /></picture>
      </a>
    </td>
    <td>
      <a href="https://www.bilibili.com/video/BV1WEcxzFEAT" target="_blank">
        <picture>
          <img alt="إنسان Xiaozhi الرقمي مع الإيقاظ الصوتي" src="../images/demo8.png" /></picture>
      </a>
    </td>
    <td>
      <a href="https://www.bilibili.com/video/BV1CKVz6UEuB" target="_blank">
        <picture>
          <img alt="الاتصال بين جهازين" src="../images/demo0.png" /></picture>
      </a>
    </td>
    <td>
      <a href="https://www.bilibili.com/video/BV1C1tCzUEZh" target="_blank">
        <picture>
          <img alt="سيناريو طبي معقد" src="../images/demo1.png" /></picture>
      </a>
    </td>
  </tr>
  <tr>
    <td>
      <a href="https://www.bilibili.com/video/BV1VC96Y5EMH" target="_blank">
        <picture>
          <img alt="تشغيل الموسيقى، والاستعلام عن الطقس، وقراءة الأخبار" src="../images/demo7.png" /></picture>
      </a>
    </td>
    <td>
      <a href="https://www.bilibili.com/video/BV12J7WzBEaH" target="_blank">
        <picture>
          <img alt="المقاطعة الفورية" src="../images/demo10.png" /></picture>
      </a>
    </td>
    <td>
      <a href="https://www.bilibili.com/video/BV1Co76z7EvK" target="_blank">
        <picture>
          <img alt="التقاط صورة للتعرف على الأشياء" src="../images/demo12.png" /></picture>
      </a>
    </td>
    <td>
      <a href="https://www.bilibili.com/video/BV1pNXWYGEx1" target="_blank">
        <picture>
          <img alt="تشغيل وإيقاف الأجهزة المنزلية" src="../images/demo5.png" /></picture>
      </a>
    </td>
    <td>
      <a href="https://www.bilibili.com/video/BV1TJ7WzzEo6" target="_blank">
        <picture>
          <img alt="مهام الأوامر المتعددة" src="../images/demo11.png" /></picture>
      </a>
    </td>
  </tr>
  <tr>
    <td>
      <a href="https://www.bilibili.com/video/BV1ZQKUzYExM" target="_blank">
        <picture>
          <img alt="نقطة وصول MCP" src="../images/demo13.png" /></picture>
      </a>
    </td>
    <td>
      <a href="https://www.bilibili.com/video/BV1zUW5zJEkq" target="_blank">
        <picture>
          <img alt="إرسال الأوامر عبر MQTT" src="../images/demo4.png" /></picture>
      </a>
    </td>
    <td>
      <a href="https://www.bilibili.com/video/BV1Exu3zqEDe" target="_blank">
        <picture>
          <img alt="التعرف على بصمة الصوت" src="../images/demo14.png" /></picture>
      </a>
    </td>
    <td>
      <a href="https://www.bilibili.com/video/BV1CDKWemEU6" target="_blank">
        <picture>
          <img alt="نبرة صوت مخصصة" src="../images/demo2.png" /></picture>
      </a>
    </td>
    <td>
      <a href="https://www.bilibili.com/video/BV12yA2egEaC" target="_blank">
        <picture>
          <img alt="التحدث بالكانتونية" src="../images/demo3.png" /></picture>
      </a>
    </td>
  </tr>
</table>

---

## تنبيهات ⚠️

1. هذا المشروع برنامج مفتوح المصدر، ولا تربطه أي شراكة تجارية بمزودي خدمات API من أطراف ثالثة يتصل بهم (منها على سبيل المثال لا الحصر منصات التعرف على الكلام والنماذج الكبيرة وتحويل النص إلى كلام)، ولا يقدّم أي ضمان لجودة خدماتهم أو لأمان الأموال لديهم. ننصح المستخدمين بتفضيل المزودين الحاصلين على التراخيص التجارية اللازمة، وبقراءة اتفاقيات الخدمة وسياسات الخصوصية لديهم بعناية. لا يحتفظ هذا البرنامج بأي مفاتيح حسابات، ولا يتدخل في تدفق الأموال، ولا يتحمل خطر خسارة المبالغ المشحونة.

2. وظائف هذا المشروع غير مكتملة، ولم يجتز تقييم أمن الشبكات، فلا تستخدمه في بيئات الإنتاج. وإذا نشرته للتعلّم على شبكة عامة، فتأكد من اتخاذ إجراءات الحماية اللازمة.

---

## وثائق النشر

![Banners](../images/banner2.png)

يقدّم هذا المشروع طريقتين للنشر، فاختر ما يناسب احتياجاتك:

#### 🚀 اختيار طريقة النشر
| طريقة النشر | المزايا | الحالات المناسبة | وثائق النشر | متطلبات الموارد | دروس الفيديو | 
|---------|------|---------|---------|---------|---------|
| **التثبيت المبسّط** | حوار ذكي، إدارة وكيل واحد | بيئات بموارد محدودة، البيانات محفوظة في ملفات الإعداد، لا حاجة إلى قاعدة بيانات | [①نسخة Docker](../Deployment.md#%E6%96%B9%E5%BC%8F%E4%B8%80docker%E5%8F%AA%E8%BF%90%E8%A1%8Cserver) / [②النشر من الكود المصدري](../Deployment.md#%E6%96%B9%E5%BC%8F%E4%BA%8C%E6%9C%AC%E5%9C%B0%E6%BA%90%E7%A0%81%E5%8F%AA%E8%BF%90%E8%A1%8Cserver)| يحتاج `FunASR` المحلي إلى ذاكرة أكبر؛ أما الاعتماد على واجهات API بالكامل فيُبقي استهلاك الموارد منخفضًا | - | 
| **التثبيت الكامل للوحدات** | حوار ذكي، إدارة عدة مستخدمين، إدارة عدة وكلاء، واجهة لوحة التحكم الذكية | تجربة كل الوظائف، البيانات محفوظة في قاعدة بيانات |[①نسخة Docker](../Deployment_all.md#%E6%96%B9%E5%BC%8F%E4%B8%80docker%E8%BF%90%E8%A1%8C%E5%85%A8%E6%A8%A1%E5%9D%97) / [②النشر من الكود المصدري](../Deployment_all.md#%E6%96%B9%E5%BC%8F%E4%BA%8C%E6%9C%AC%E5%9C%B0%E6%BA%90%E7%A0%81%E8%BF%90%E8%A1%8C%E5%85%A8%E6%A8%A1%E5%9D%97) / [③درس نشر الكود المصدري مع التحديث التلقائي](../dev-ops-integration.md) | يحتاج `FunASR` المحلي إلى ذاكرة أكبر إضافةً إلى موارد قاعدة البيانات؛ أما الاعتماد على واجهات API بالكامل فيُبقي استهلاك الموارد منخفضًا| [فيديو تعليمي لتشغيل الكود المصدري محليًا](https://www.bilibili.com/video/BV1wBJhz4Ewe) |

للأسئلة الشائعة والدروس ذات الصلة، راجع [هذا الرابط](../FAQ.md)

> 💡 ملاحظة: فيما يلي منصة اختبار منشورة بأحدث كود، ويمكنك عند الحاجة تثبيت البرنامج الثابت (firmware) على جهازك واختبارها. تتسع لـ 6 مستخدمين متزامنين، وتُمسح البيانات يوميًا.

```
عنوان لوحة التحكم الذكية: https://2662r3426b.vicp.fun
عنوان لوحة التحكم الذكية (H5): https://2662r3426b.vicp.fun/h5/index.html

أداة اختبار الخدمة: https://2662r3426b.vicp.fun/test/
عنوان واجهة OTA: https://2662r3426b.vicp.fun/xiaozhi/ota/
عنوان واجهة Websocket: wss://2662r3426b.vicp.fun/xiaozhi/v1/
```

#### 🚩 شرح الإعدادات والتوصيات
> [!Note]
> يقدّم هذا المشروع خيارين للإعداد:
> 
> 1. `الإعداد المجاني للمبتدئين`: مناسب للاستخدام الشخصي والمنزلي، وكل المكونات تستخدم حلولًا مجانية، فلا حاجة إلى أي دفع إضافي.
> 
> 2. `الإعداد المتدفق`: مناسب للعروض التوضيحية والتدريب والحالات التي يزيد فيها عدد المستخدمين المتزامنين على 2. يستخدم المعالجة المتدفقة (streaming) لاستجابة أسرع وتجربة أفضل.
> 
> بدءًا من الإصدار `0.5.2` يدعم المشروع الإعداد المتدفق. ومقارنةً بالإصدارات السابقة، تحسّنت سرعة الاستجابة بنحو `2.5 ثانية`، وهذا يحسّن تجربة المستخدم كثيرًا.

| اسم الوحدة | الإعداد المجاني للمبتدئين | الإعداد المتدفق |
|:---:|:---:|:---:|
| ASR(التعرف على الكلام) | FunASR(محلي) | 👍XunfeiStreamASR(Xunfei المتدفق) |
| LLM(النموذج الكبير) | glm-4-flash(Zhipu) | 👍qwen-flash(Alibaba Bailian) |
| VLLM(نموذج الرؤية الكبير) | glm-4v-flash(Zhipu) | 👍qwen3.5-flash(Alibaba Bailian) |
| TTS(تحويل النص إلى كلام) | EdgeTTS(Microsoft) | 👍HuoshanDoubleStreamTTS(Volcano المتدفق) |
| Intent(التعرف على النية) | function_call(استدعاء الدوال) | function_call(استدعاء الدوال) |
| Memory(وظيفة الذاكرة) | mem_local_short(ذاكرة محلية قصيرة المدى) | mem_local_short(ذاكرة محلية قصيرة المدى) |

إذا كان زمن استجابة كل مكوّن يهمك، فراجع [تقرير اختبار أداء مكونات Xiaozhi](https://github.com/xinnan-tech/xiaozhi-performance-research)، واختبر في بيئتك باتباع طريقة الاختبار في التقرير.

#### 🔧 أدوات الاختبار
يقدّم هذا المشروع أدوات الاختبار التالية لمساعدتك على التحقق من النظام واختيار النماذج المناسبة:

| اسم الأداة | المسار | طريقة الاستخدام | الوظيفة |
|:---:|:---|:---:|:---:|
| أداة اختبار التفاعل الصوتي | main》digital-human》index.html | في `main/digital-human` ثبّت الاعتماديات كما يشرح ملف README الخاص بها، ثم شغّل `python start.py` وافتح `http://127.0.0.1:8006/index.html` | تختبر تشغيل الصوت واستقباله، وتتحقق من سلامة معالجة الصوت في جانب Python |
| أداة اختبار استجابة النماذج | main》xiaozhi-server》performance_tester.py | نفّذ `python performance_tester.py` | تختبر سرعة استجابة الوحدات الأساسية مثل ASR(التعرف على الكلام) وLLM(النموذج الكبير) وVLLM(نموذج الرؤية) وTTS(تحويل النص إلى كلام) |

> 💡 ملاحظة: عند اختبار سرعة النماذج، تُختبر فقط النماذج التي أُعدّت مفاتيحها.

---
## قائمة الميزات ✨
### المُنجَز ✅
![مخطط بنية التثبيت الكامل للوحدات](../images/deploy2.png)
| الوحدة | الوصف |
|:---:|:---|
| البنية الأساسية | مبنية على [بوابة MQTT+UDP](https://github.com/xinnan-tech/xiaozhi-esp32-server/blob/main/docs/mqtt-gateway-integration.md) وخادمَي WebSocket وHTTP، وتوفر نظامًا كاملًا لإدارة لوحة التحكم والمصادقة |
| التفاعل الصوتي | يدعم ASR المتدفق(التعرف على الكلام) وTTS المتدفق(تحويل النص إلى كلام) وVAD(كشف النشاط الصوتي)، ويدعم التعرف على عدة لغات ومعالجة الصوت |
| التعرف على بصمة الصوت | يدعم تسجيل بصمات الصوت لعدة مستخدمين وإدارتها والتعرف عليها، ويعمل بالتوازي مع ASR ليتعرف على هوية المتحدث فورًا ويمررها إلى LLM لردود مخصصة |
| الحوار الذكي | يدعم عدة نماذج LLM(نماذج لغوية كبيرة) للحوار الذكي |
| الإدراك البصري | يدعم عدة نماذج VLLM(نماذج رؤية كبيرة) للتفاعل متعدد الوسائط |
| التعرف على النية | يدعم التعرف على النية عبر LLM خارجي قابل للتبديل، واستدعاء LLM للدوال ذاتيًا (function calling)، ويوفر آلية لمعالجة النية قائمة على الإضافات |
| نظام الذاكرة | يدعم الذاكرة المحلية قصيرة المدى، وواجهة ذاكرة mem0ai، وذاكرة PowerMem الذكية، مع تلخيص الذاكرة |
| قاعدة المعرفة | يدعم قاعدة معرفة RAGFlow، فيقرر LLM بعد استلام سؤال المستخدم هل يستدعي قاعدة المعرفة، ثم يجيب عن السؤال |
| استدعاء الأدوات | يدعم بروتوكول IOT في العميل، وبروتوكول MCP في العميل، وبروتوكول MCP في الخادم، وبروتوكول نقاط وصول MCP، ودوال الأدوات المخصصة |
| إرسال الأوامر | يدعم إرسال أوامر MCP من لوحة التحكم الذكية إلى أجهزة ESP32 عبر بروتوكول MQTT |
| لوحة الإدارة | توفر واجهة إدارة على الويب، وتدعم إدارة المستخدمين وإعدادات النظام وإدارة الأجهزة؛ وتتوفر الواجهة بالصينية المبسطة والصينية التقليدية والإنجليزية والألمانية والفيتنامية والبرتغالية البرازيلية |
| أدوات الاختبار | توفر أداة لاختبار أداء استجابة النماذج وأداة لاختبار التفاعل الصوتي |
| دعم النشر | يدعم النشر عبر Docker والنشر المحلي، ويوفر إدارة كاملة لملفات الإعداد |
| نظام الإضافات | يدعم توسيع الوظائف بالإضافات وتطوير إضافات مخصصة؛ تُحمَّل ملفات الإضافات الجديدة تلقائيًا عند الاتصال التالي للجهاز، أما تعديل كود إضافة محمّلة بالفعل فيتطلب إعادة تشغيل الخدمة |

### قيد التطوير 🚧

لمتابعة تقدّم خطة التطوير، [انقر هنا](https://github.com/users/xinnan-tech/projects/3). للأسئلة الشائعة والدروس ذات الصلة، راجع [هذا الرابط](../FAQ.md)

إذا كنت مطوّر برمجيات، فهذه [رسالة مفتوحة إلى المطورين](../contributor_open_letter.md)، ونرحب بانضمامك!

---

## منظومة المنتج 👬
Xiaozhi منظومة متكاملة؛ وأثناء استخدامك لهذا المنتج يمكنك أيضًا الاطلاع على [مشاريع مميزة](https://github.com/78/xiaozhi-esp32/blob/main/README_zh.md#%E7%9B%B8%E5%85%B3%E5%BC%80%E6%BA%90%E9%A1%B9%E7%9B%AE) أخرى في هذه المنظومة

---

## المنصات والمكونات المدعومة 📋
### نماذج اللغة LLM

| طريقة الاستخدام | المنصات المدعومة | المنصات المجانية |
|:---:|:---:|:---:|
| استدعاء واجهة OpenAI | Alibaba Bailian, Volcano Engine, DeepSeek, Zhipu, Gemini, iFLYTEK, LM Studio | Zhipu, Gemini |
| استدعاء واجهة Ollama | Ollama | - |
| استدعاء واجهة Dify | Dify | - |
| استدعاء واجهة FastGPT | FastGPT | - |
| استدعاء واجهة Coze | Coze | - |
| استدعاء واجهة Xinference | Xinference | - |
| استدعاء واجهة HomeAssistant | HomeAssistant | - |

في الواقع، يمكن ربط أي LLM يدعم استدعاء واجهة OpenAI واستخدامه.

---

### نماذج الرؤية VLLM

| طريقة الاستخدام | المنصات المدعومة | المنصات المجانية |
|:---:|:---:|:---:|
| استدعاء واجهة OpenAI | Alibaba Bailian, Zhipu ChatGLMVLLM, iFLYTEK | Zhipu ChatGLMVLLM |

في الواقع، يمكن ربط أي VLLM يدعم استدعاء واجهة OpenAI واستخدامه.

---

### TTS تحويل النص إلى كلام

| طريقة الاستخدام | المنصات المدعومة | المنصات المجانية |
|:---:|:---:|:---:|
| استدعاء واجهات API | EdgeTTS, iFLYTEK, Volcano Engine, Tencent Cloud, Alibaba Cloud and Bailian, CosyVoiceSiliconflow, TTS302AI, CozeCnTTS, CustomTTS, OpenAITTS, MinimaxTTS | EdgeTTS, CosyVoiceSiliconflow(جزئيًا) |
| خدمات محلية | FishSpeech, GPT_SOVITS_V2, GPT_SOVITS_V3, IndexStreamTTS, PaddleSpeechTTS | IndexStreamTTS, PaddleSpeechTTS, FishSpeech, GPT_SOVITS_V2, GPT_SOVITS_V3 |

---

### VAD كشف النشاط الصوتي

| النوع | اسم المنصة | طريقة الاستخدام | التسعير | ملاحظات |
|:---:|:---------:|:----:|:----:|:--:|
| VAD | SileroVAD | استخدام محلي | مجاني | |

---

### ASR التعرف على الكلام

| طريقة الاستخدام | المنصات المدعومة | المنصات المجانية |
|:---:|:---:|:---:|
| استخدام محلي | FunASR, SherpaASR, SherpaParaformerASR, VoskASR | FunASR, SherpaASR, SherpaParaformerASR, VoskASR |
| استدعاء واجهات API | FunASRServer, Volcano Engine, iFLYTEK, Tencent Cloud, Alibaba Cloud and Bailian, Baidu Cloud, OpenAI ASR, GroqASR, Qwen3ASRFlash | FunASRServer |

---

### التعرف على بصمة الصوت

| طريقة الاستخدام | المنصات المدعومة | المنصات المجانية |
|:---:|:---:|:---:|
| استدعاء واجهات API | خدمة بصمة الصوت (voiceprint-api) | - |

يتطلب التعرف على بصمة الصوت نشر خدمة [voiceprint-api](https://github.com/xinnan-tech/voiceprint-api) مستقلة (مبنية على 3D-Speaker) مع MySQL. راجع [دليل دمج بصمة الصوت](../voiceprint-integration.md).

---

### تخزين الذاكرة

| النوع | اسم المنصة | طريقة الاستخدام | التسعير | ملاحظات |
|:------:|:---------------:|:----:|:---------:|:--:|
| ذاكرة | mem0ai | استدعاء واجهات API | حصة 1000 طلب شهريًا | |
| ذاكرة | [powermem](../powermem-integration.md) | تلخيص محلي | يعتمد على LLM وقاعدة البيانات | مفتوح المصدر من OceanBase، ويدعم الاسترجاع الذكي |
| ذاكرة | mem_local_short | تلخيص محلي | مجاني | |
| ذاكرة | nomem | وضع بدون ذاكرة | مجاني | |
| ذاكرة | mem_report_only | تقرير فقط | مجاني | يرسل سجلات الدردشة فقط، دون تلخيص للذاكرة |

---

### التعرف على النية

| النوع | اسم المنصة | طريقة الاستخدام | التسعير | ملاحظات |
|:------:|:-------------:|:----:|:-------:|:---------------------:|
| نية | intent_llm | استدعاء واجهات API | بناءً على تسعير LLM | يتعرف على النية عبر النموذج الكبير، وقدرته على التعميم قوية |
| نية | function_call | استدعاء واجهات API | بناءً على تسعير LLM | ينفذ النية عبر استدعاء الدوال في النموذج الكبير، سريع ونتيجته جيدة |
| نية | nointent | وضع بدون نية | مجاني | لا يتعرف على النية، ويعيد نتيجة الحوار مباشرة |

---

### Rag التوليد المعزز بالاسترجاع

| النوع | اسم المنصة | طريقة الاستخدام | التسعير | ملاحظات |
|:------:|:-------------:|:----:|:-------:|:---------------------:|
| Rag | ragflow | استدعاء واجهات API | يُحتسب حسب الرموز (tokens) المستهلكة في التقطيع وتجزئة الكلمات | يستخدم ميزة التوليد المعزز بالاسترجاع في RagFlow لتقديم ردود حوارية أدق |

---

## شكر وتقدير 🙏

| الشعار | المشروع/الشركة | الوصف |
|:---:|:---:|:---|
| <img src="../images/logo_bailing.png" width="160"> | [Bailing Voice Dialogue Robot](https://github.com/wwbin2017/bailing) | هذا المشروع مستوحى من [Bailing Voice Dialogue Robot](https://github.com/wwbin2017/bailing) ومبني عليه |
| <img src="../images/logo_tenclass.png" width="160"> | [Tenclass](https://www.tenclass.com/) | شكرًا لـ [Tenclass](https://www.tenclass.com/) على وضع بروتوكولات اتصال قياسية وحلول توافق مع أجهزة متعددة وتطبيقات عملية لحالات التزامن العالي في منظومة Xiaozhi، وعلى تقديم دعم كامل بالوثائق التقنية لهذا المشروع |
| <img src="../images/logo_xuanfeng.png" width="160"> | [Xuanfeng Technology](https://github.com/Eric0308) | شكرًا لـ [Xuanfeng Technology](https://github.com/Eric0308) على مساهمتها بكود إطار استدعاء الدوال وبروتوكول اتصال MCP وآلية الاستدعاء القائمة على الإضافات. وبفضل نظام موحد لجدولة الأوامر وقدرات التوسع الديناميكي، تحسنت كثيرًا كفاءة التفاعل وقابلية توسيع الوظائف في الأجهزة الطرفية (IoT) |
| <img src="../images/logo_junsen.png" width="160"> | [huangjunsen](https://github.com/huangjunsen0406) | شكرًا لـ [huangjunsen](https://github.com/huangjunsen0406) على مساهمته بوحدة `لوحة التحكم الذكية للجوال`، التي تتيح تحكمًا فعالًا وتفاعلًا فوريًا عبر الأجهزة المحمولة، فتزيد كثيرًا سهولة تشغيل النظام وكفاءة إدارته على الأجهزة المحمولة. |
| <img src="../images/logo_huiyuan.png" width="160"> | [Huiyuan Design](http://ui.kwd988.net/) | شكرًا لـ [Huiyuan Design](http://ui.kwd988.net/) على تقديم حلول بصرية احترافية لهذا المشروع، مستفيدةً من خبرتها العملية في التصميم لأكثر من ألف شركة لتحسين تجربة المستخدم في هذا المشروع |
| <img src="../images/logo_qinren.png" width="160"> | [Xi'an Qinren Information Technology](https://www.029app.com/) | شكرًا لـ [Xi'an Qinren Information Technology](https://www.029app.com/) على تعميق الهوية البصرية لهذا المشروع، وضمان اتساق أسلوب التصميم العام وقابليته للتوسع في التطبيقات متعددة الحالات |
| <img src="../images/logo_contributors.png" width="160"> | [المساهمون في الكود](https://github.com/xinnan-tech/xiaozhi-esp32-server/graphs/contributors) | شكرًا لـ [جميع المساهمين في الكود](https://github.com/xinnan-tech/xiaozhi-esp32-server/graphs/contributors)، فجهودكم جعلت المشروع أكثر متانة وقوة. |


<a href="https://www.star-history.com/?repos=xinnan-tech%2Fxiaozhi-esp32-server&type=date&legend=top-left">
 <picture>
   <source media="(prefers-color-scheme: dark)" srcset="https://api.star-history.com/chart?repos=xinnan-tech/xiaozhi-esp32-server&type=date&theme=dark&legend=top-left&sealed_token=cQovHKgZjqEnQ-svfYfN392irNvGuq-6pyv4cA8nd2jQEhQLz1ETV4YHTVk2UZyLMFbCQuZA7jduRh3YbeK5WPYaRLrfmIimGQa3lram652jJL9oQk-UuSZA5H6L4dPIhZc8KCc-Ur_UAUNbly7TePpnTR2otGknBLCOjOliD4fk1st6z7tPEDVjSRx5" />
   <source media="(prefers-color-scheme: light)" srcset="https://api.star-history.com/chart?repos=xinnan-tech/xiaozhi-esp32-server&type=date&legend=top-left&sealed_token=cQovHKgZjqEnQ-svfYfN392irNvGuq-6pyv4cA8nd2jQEhQLz1ETV4YHTVk2UZyLMFbCQuZA7jduRh3YbeK5WPYaRLrfmIimGQa3lram652jJL9oQk-UuSZA5H6L4dPIhZc8KCc-Ur_UAUNbly7TePpnTR2otGknBLCOjOliD4fk1st6z7tPEDVjSRx5" />
   <img alt="Star History Chart" src="https://api.star-history.com/chart?repos=xinnan-tech/xiaozhi-esp32-server&type=date&legend=top-left&sealed_token=cQovHKgZjqEnQ-svfYfN392irNvGuq-6pyv4cA8nd2jQEhQLz1ETV4YHTVk2UZyLMFbCQuZA7jduRh3YbeK5WPYaRLrfmIimGQa3lram652jJL9oQk-UuSZA5H6L4dPIhZc8KCc-Ur_UAUNbly7TePpnTR2otGknBLCOjOliD4fk1st6z7tPEDVjSRx5" />
 </picture>
</a>
