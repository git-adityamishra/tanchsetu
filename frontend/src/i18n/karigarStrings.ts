export type KarigarLang = 'hi' | 'bn' | 'kn' | 'te' | 'en';

export type JobBagStatusKey =
  | 'OPEN'
  | 'PAUSED_ANOMALY'
  | 'DOOT_VERIFIED'
  | 'AWAITING_VOICE_OTP'
  | 'SETTLED';

export interface KarigarLanguageOption {
  code: KarigarLang;
  bcp47: string;
  nativeLabel: string;
  englishLabel: string;
}

export interface KarigarStrings {
  banner: {
    title: string;
    subtitle: string;
    zeroFeeBadge: string;
    languageLabel: string;
  };
  balances: {
    fineGoldOpenBalance: string;
    totalFineGoldIssued: string;
    totalFineGoldCrafted: string;
    cumulativeFyMajuri: string;
    gramsUnit: string;
  };
  complianceBadges: {
    panVerified: string;
    panMissing: string;
    gstRegistered: string;
    gstUnregistered: string;
    noRcmBadge: string;
    noRcmHint: string;
  };
  statuses: Record<JobBagStatusKey, string>;
  jobBag: {
    sectionTitle: string;
    emptyState: string;
    bagId: string;
    challanNo: string;
    category: string;
    issuedGross: string;
    issuedTouch: string;
    issuedFine: string;
    returnedGross: string;
    returnedTouch: string;
    dueDate: string;
    dootCaseToken: string;
    majuriBill: string;
    tdsDeducted: string;
    netCashPayable: string;
  };
  audio: {
    listenButton: string;
    stopButton: string;
    playingSarvam: string;
    playingBrowserFallback: string;
    ttsUnsupported: string;
  };
  voiceOtp: {
    sectionTitle: string;
    promptInstruction: string;
    otpInputLabel: string;
    otpPlaceholder: string;
    approveButton: string;
    approvingButton: string;
    verifiedBadge: string;
    invalidOtpError: string;
    dualPartyGuarantee: string;
  };
  upiReceipt: {
    header: string;
    testModeBadge: string;
    payoutId: string;
    utrNumber: string;
    paymentMode: string;
    netCredited: string;
    processedAt: string;
    whatsappDispatched: string;
    statusProcessed: string;
  };
  certificate: {
    headerTitle: string;
    headerSubtitle: string;
    artisanName: string;
    artisanId: string;
    credentialType: string;
    verifiedCompletedBags: string;
    totalBagsHandled: string;
    fineGoldOpenBalance: string;
    totalFineGoldCrafted: string;
    cumulativeFyMajuri: string;
    dpdpConsentHash: string;
    dpdpAuditNote: string;
    exportedAt: string;
    zeroFeeGuarantee: string;
    openCertificateButton: string;
    printPdfButton: string;
    closeButton: string;
  };
}

export const KARIGAR_LANGUAGE_OPTIONS: readonly KarigarLanguageOption[] = [
  { code: 'hi', bcp47: 'hi-IN', nativeLabel: 'हिन्दी', englishLabel: 'Hindi' },
  { code: 'bn', bcp47: 'bn-IN', nativeLabel: 'বাংলা', englishLabel: 'Bengali' },
  { code: 'kn', bcp47: 'kn-IN', nativeLabel: 'ಕನ್ನಡ', englishLabel: 'Kannada' },
  { code: 'te', bcp47: 'te-IN', nativeLabel: 'తెలుగు', englishLabel: 'Telugu' },
  { code: 'en', bcp47: 'en-IN', nativeLabel: 'English', englishLabel: 'English' },
] as const;

export const KARIGAR_STRINGS: Record<KarigarLang, KarigarStrings> = {
  en: {
    banner: {
      title: '₹0 Forever — Free Karigar Portal',
      subtitle: 'Your gold ledger, Voice-OTP approvals, and portable work history are always free.',
      zeroFeeBadge: '₹0 Artisan Fee',
      languageLabel: 'Language',
    },
    balances: {
      fineGoldOpenBalance: 'Open Fine Gold Balance',
      totalFineGoldIssued: 'Total Fine Gold Issued',
      totalFineGoldCrafted: 'Total Verified Fine Gold Crafted',
      cumulativeFyMajuri: 'Cumulative FY Majuri',
      gramsUnit: 'g',
    },
    complianceBadges: {
      panVerified: 'PAN Linked (194C Standard)',
      panMissing: 'PAN Missing (ITA 2025 Sec 397 / legacy 206AA — 20% TDS Risk)',
      gstRegistered: 'GST Registered',
      gstUnregistered: 'Unregistered Karigar',
      noRcmBadge: 'NO Section 9(4) RCM',
      noRcmHint: 'Principal jeweller pays zero reverse-charge GST on unregistered job-work.',
    },
    statuses: {
      OPEN: 'Open (In Progress)',
      PAUSED_ANOMALY: 'Paused — Anomaly Review',
      DOOT_VERIFIED: 'Doot Verified',
      AWAITING_VOICE_OTP: 'Awaiting Voice-OTP',
      SETTLED: 'Settled & Paid',
    },
    jobBag: {
      sectionTitle: 'My Job Bags & Settlements',
      emptyState: 'No job bags assigned yet.',
      bagId: 'Job Bag ID',
      challanNo: 'Rule 55 Challan',
      category: 'Jewellery Category',
      issuedGross: 'Issued Gross',
      issuedTouch: 'Issued Touch',
      issuedFine: 'Issued Fine Gold',
      returnedGross: 'Returned Gross',
      returnedTouch: 'Returned Touch',
      dueDate: 'Due Date',
      dootCaseToken: 'Doot Case Token',
      majuriBill: 'Majuri Bill',
      tdsDeducted: 'TDS Deducted',
      netCashPayable: 'Net Cash Payable',
    },
    audio: {
      listenButton: 'Listen to Ledger',
      stopButton: 'Stop Audio',
      playingSarvam: 'Playing Sarvam Bulbul Voice',
      playingBrowserFallback: 'Playing Browser Speech',
      ttsUnsupported: 'Voice playback unavailable on this device',
    },
    voiceOtp: {
      sectionTitle: 'Dual-Party Voice-OTP Approval',
      promptInstruction: 'Confirm the spoken settlement OTP before releasing UPI majuri.',
      otpInputLabel: 'Spoken Voice-OTP',
      otpPlaceholder: 'Enter 6-digit Voice-OTP',
      approveButton: 'Approve & Receive UPI Majuri',
      approvingButton: 'Verifying Voice-OTP...',
      verifiedBadge: 'Voice-OTP Verified',
      invalidOtpError: 'Incorrect Voice-OTP. Please re-check the spoken code.',
      dualPartyGuarantee: 'No settlement closes without your explicit Voice-OTP consent.',
    },
    upiReceipt: {
      header: 'UPI Majuri Payout Receipt',
      testModeBadge: 'RazorpayX Test Mode',
      payoutId: 'Payout ID',
      utrNumber: 'UPI UTR Reference',
      paymentMode: 'Mode',
      netCredited: 'Net Amount Credited',
      processedAt: 'Processed At',
      whatsappDispatched: 'WhatsApp Vernacular Receipt Sent',
      statusProcessed: 'PROCESSED',
    },
    certificate: {
      headerTitle: 'Portable Karigar Work-History Certificate',
      headerSubtitle: 'Verified Digital Bullion Craftsmanship & Income Credential',
      artisanName: 'Karigar Name',
      artisanId: 'Karigar ID',
      credentialType: 'Credential Type',
      verifiedCompletedBags: 'Verified Completed Job Bags',
      totalBagsHandled: 'Total Job Bags Handled',
      fineGoldOpenBalance: 'Open Fine Gold Balance',
      totalFineGoldCrafted: 'Total Verified Fine Gold Crafted',
      cumulativeFyMajuri: 'Cumulative FY Majuri Earned',
      dpdpConsentHash: 'DPDP Consent Hash (SHA-256)',
      dpdpAuditNote: 'Issued with artisan voice-consent under DPDP Act 2023 portability rights.',
      exportedAt: 'Certificate Issued On',
      zeroFeeGuarantee: '₹0 Forever — Free Karigar Portal',
      openCertificateButton: 'Work-History Certificate',
      printPdfButton: 'Print / Save PDF',
      closeButton: 'Close',
    },
  },

  hi: {
    banner: {
      title: '₹0 हमेशा के लिए — निःशुल्क कारीगर पोर्टल',
      subtitle: 'आपका सोना खाता, वॉइस-ओटीपी स्वीकृति और कार्य-इतिहास प्रमाणपत्र हमेशा मुफ्त है।',
      zeroFeeBadge: '₹0 कारीगर शुल्क',
      languageLabel: 'भाषा',
    },
    balances: {
      fineGoldOpenBalance: 'बकाया शुद्ध सोना (फाइन गोल्ड)',
      totalFineGoldIssued: 'कुल जारी शुद्ध सोना',
      totalFineGoldCrafted: 'कुल सत्यापित निर्मित शुद्ध सोना',
      cumulativeFyMajuri: 'वित्त वर्ष कुल मजूरी',
      gramsUnit: 'ग्राम',
    },
    complianceBadges: {
      panVerified: 'पैन सत्यापित (धारा 194C मानक)',
      panMissing: 'पैन नहीं जुड़ा (धारा 397 / पूर्व 206AA — 20% टीडीएस जोखिम)',
      gstRegistered: 'जीएसटी पंजीकृत',
      gstUnregistered: 'अपंजीकृत कारीगर',
      noRcmBadge: 'कोई धारा 9(4) RCM नहीं',
      noRcmHint: 'अपंजीकृत कारीगर जॉब-वर्क पर मुख्य जौहरी को रिवर्स-चार्ज जीएसटी नहीं देना होता।',
    },
    statuses: {
      OPEN: 'खुला (कार्य प्रगति पर)',
      PAUSED_ANOMALY: 'रुका हुआ — विसंगति जाँच',
      DOOT_VERIFIED: 'दूत द्वारा सत्यापित',
      AWAITING_VOICE_OTP: 'वॉइस-ओटीपी प्रतीक्षित',
      SETTLED: 'निपटान व भुगतान पूर्ण',
    },
    jobBag: {
      sectionTitle: 'मेरे जॉब बैग और निपटान',
      emptyState: 'अभी कोई जॉब बैग आवंटित नहीं है।',
      bagId: 'जॉब बैग आईडी',
      challanNo: 'नियम 55 चालान',
      category: 'आभूषण श्रेणी',
      issuedGross: 'जारी सकल वजन',
      issuedTouch: 'जारी टंच',
      issuedFine: 'जारी शुद्ध सोना',
      returnedGross: 'वापसी सकल वजन',
      returnedTouch: 'वापसी टंच',
      dueDate: 'नियत तिथि',
      dootCaseToken: 'दूत केस टोकन',
      majuriBill: 'मजूरी बिल',
      tdsDeducted: 'टीडीएस कटौती',
      netCashPayable: 'शुद्ध देय राशि',
    },
    audio: {
      listenButton: 'खाता सुनें',
      stopButton: 'आवाज़ रोकें',
      playingSarvam: 'सर्वम बुलबुल आवाज़ चल रही है',
      playingBrowserFallback: 'ब्राउज़र आवाज़ चल रही है',
      ttsUnsupported: 'इस डिवाइस पर आवाज़ उपलब्ध नहीं है',
    },
    voiceOtp: {
      sectionTitle: 'द्विपक्षीय वॉइस-ओटीपी स्वीकृति',
      promptInstruction: 'यूपीआई मजूरी भुगतान से पहले सुनाया गया वॉइस-ओटीपी दर्ज करें।',
      otpInputLabel: 'बोला गया वॉइस-ओटीपी',
      otpPlaceholder: '6 अंकों का वॉइस-ओटीपी दर्ज करें',
      approveButton: 'स्वीकृत करें और यूपीआई मजूरी पाएं',
      approvingButton: 'वॉइस-ओटीपी जाँचा जा रहा है...',
      verifiedBadge: 'वॉइस-ओटीपी सत्यापित',
      invalidOtpError: 'गलत वॉइस-ओटीपी। कृपया सुनाया गया कोड दोबारा जाँचें।',
      dualPartyGuarantee: 'आपकी वॉइस-ओटीपी सहमति के बिना कोई निपटान बंद नहीं होगा।',
    },
    upiReceipt: {
      header: 'यूपीआई मजूरी भुगतान रसीद',
      testModeBadge: 'रेज़रपेएक्स टेस्ट मोड',
      payoutId: 'पेआउट आईडी',
      utrNumber: 'यूपीआई यूटीआर संदर्भ',
      paymentMode: 'भुगतान माध्यम',
      netCredited: 'खाते में जमा शुद्ध राशि',
      processedAt: 'भुगतान समय',
      whatsappDispatched: 'व्हाट्सएप पर स्थानीय भाषा रसीद भेजी गई',
      statusProcessed: 'भुगतान सफल',
    },
    certificate: {
      headerTitle: 'पोर्टेबल कारीगर कार्य-इतिहास प्रमाणपत्र',
      headerSubtitle: 'सत्यापित डिजिटल स्वर्ण कारीगरी एवं आय प्रमाणपत्र',
      artisanName: 'कारीगर का नाम',
      artisanId: 'कारीगर आईडी',
      credentialType: 'प्रमाणपत्र प्रकार',
      verifiedCompletedBags: 'सत्यापित पूर्ण जॉब बैग',
      totalBagsHandled: 'कुल संभाले गए जॉब बैग',
      fineGoldOpenBalance: 'वर्तमान बकाया शुद्ध सोना',
      totalFineGoldCrafted: 'कुल सत्यापित निर्मित शुद्ध सोना',
      cumulativeFyMajuri: 'वित्त वर्ष कुल अर्जित मजूरी',
      dpdpConsentHash: 'DPDP सहमति हैश (SHA-256)',
      dpdpAuditNote: 'DPDP अधिनियम 2023 के अंतर्गत कारीगर की वॉइस-सहमति से जारी पोर्टेबल रिकॉर्ड।',
      exportedAt: 'प्रमाणपत्र जारी तिथि',
      zeroFeeGuarantee: '₹0 हमेशा के लिए — निःशुल्क कारीगर पोर्टल',
      openCertificateButton: 'कार्य-इतिहास प्रमाणपत्र',
      printPdfButton: 'प्रिंट / पीडीएफ सहेजें',
      closeButton: 'बंद करें',
    },
  },

  bn: {
    banner: {
      title: '₹0 চিরকালের জন্য — বিনামূল্যে কারিগর পোর্টাল',
      subtitle: 'আপনার সোনার খাতা, ভয়েস-ওটিপি অনুমোদন এবং কাজের ইতিহাসের শংসাপত্র সর্বদা বিনামূল্যে।',
      zeroFeeBadge: '₹0 কারিগর ফি',
      languageLabel: 'ভাষা',
    },
    balances: {
      fineGoldOpenBalance: 'বকেয়া খাঁটি সোনা (ফাইন গোল্ড)',
      totalFineGoldIssued: 'মোট ইস্যুকৃত খাঁটি সোনা',
      totalFineGoldCrafted: 'মোট যাচাইকৃত নির্মিত খাঁটি সোনা',
      cumulativeFyMajuri: 'অর্থবর্ষের মোট মজুরি',
      gramsUnit: 'গ্রাম',
    },
    complianceBadges: {
      panVerified: 'প্যান যাচাইকৃত (ধারা 194C মানক)',
      panMissing: 'প্যান যুক্ত নেই (ধারা 397 / পূর্বতন 206AA — 20% টিডিএস ঝুঁকি)',
      gstRegistered: 'জিএসটি নিবন্ধিত',
      gstUnregistered: 'অনিবন্ধিত কারিগর',
      noRcmBadge: 'কোনো ধারা 9(4) RCM নেই',
      noRcmHint: 'অনিবন্ধিত কারিগর জব-ওয়ার্কে মূল স্বর্ণকারের রিভার্স-চার্জ জিএসটি প্রযোজ্য নয়।',
    },
    statuses: {
      OPEN: 'খোলা (কাজ চলছে)',
      PAUSED_ANOMALY: 'স্থগিত — অসঙ্গতি পর্যালোচনা',
      DOOT_VERIFIED: 'দূত দ্বারা যাচাইকৃত',
      AWAITING_VOICE_OTP: 'ভয়েস-ওটিপি অপেক্ষমাণ',
      SETTLED: 'নিষ্পত্তি ও পরিশোধ সম্পন্ন',
    },
    jobBag: {
      sectionTitle: 'আমার জব ব্যাগ ও নিষ্পত্তি',
      emptyState: 'এখনও কোনো জব ব্যাগ বরাদ্দ করা হয়নি।',
      bagId: 'জব ব্যাগ আইডি',
      challanNo: 'নিয়ম 55 চালান',
      category: 'গহনার বিভাগ',
      issuedGross: 'ইস্যু মোট ওজন',
      issuedTouch: 'ইস্যু টাচ',
      issuedFine: 'ইস্যু খাঁটি সোনা',
      returnedGross: 'ফেরত মোট ওজন',
      returnedTouch: 'ফেরত টাচ',
      dueDate: 'নির্ধারিত তারিখ',
      dootCaseToken: 'দূত কেস টোকেন',
      majuriBill: 'মজুরি বিল',
      tdsDeducted: 'টিডিএস কর্তন',
      netCashPayable: 'নেট প্রদেয় নগদ',
    },
    audio: {
      listenButton: 'খাতা শুনুন',
      stopButton: 'অডিও বন্ধ করুন',
      playingSarvam: 'সর্বম বুলবুল ভয়েস চলছে',
      playingBrowserFallback: 'ব্রাউজার ভয়েস চলছে',
      ttsUnsupported: 'এই ডিভাইসে অডিও প্লেব্যাক উপলব্ধ নয়',
    },
    voiceOtp: {
      sectionTitle: 'দ্বিপাক্ষিক ভয়েস-ওটিপি অনুমোদন',
      promptInstruction: 'ইউপিআই মজুরি গ্রহণের আগে উচ্চারিত ভয়েস-ওটিপি নিশ্চিত করুন।',
      otpInputLabel: 'উচ্চারিত ভয়েস-ওটিপি',
      otpPlaceholder: '6 সংখ্যার ভয়েস-ওটিপি লিখুন',
      approveButton: 'অনুমোদন করুন ও ইউপিআই মজুরি পান',
      approvingButton: 'ভয়েস-ওটিপি যাচাই হচ্ছে...',
      verifiedBadge: 'ভয়েস-ওটিপি যাচাইকৃত',
      invalidOtpError: 'ভুল ভয়েস-ওটিপি। অনুগ্রহ করে উচ্চারিত কোড পুনরায় যাচাই করুন।',
      dualPartyGuarantee: 'আপনার ভয়েস-ওটিপি সম্মতি ছাড়া কোনো নিষ্পত্তি সম্পন্ন হবে না।',
    },
    upiReceipt: {
      header: 'ইউপিআই মজুরি পেআউট রসিদ',
      testModeBadge: 'রেজারপেএক্স টেস্ট মোড',
      payoutId: 'পেআউট আইডি',
      utrNumber: 'ইউপিআই ইউটিআর রেফারেন্স',
      paymentMode: 'মাধ্যম',
      netCredited: 'জমাকৃত নেট অর্থ',
      processedAt: 'প্রক্রিয়াকরণের সময়',
      whatsappDispatched: 'হোয়াটসঅ্যাপে মাতৃভাষায় রসিদ পাঠানো হয়েছে',
      statusProcessed: 'সম্পন্ন',
    },
    certificate: {
      headerTitle: 'পোর্টেবল কারিগর কাজের ইতিহাস শংসাপত্র',
      headerSubtitle: 'যাচাইকৃত ডিজিটাল স্বর্ণশিল্প ও আয়ের প্রমাণপত্র',
      artisanName: 'কারিগরের নাম',
      artisanId: 'কারিগর আইডি',
      credentialType: 'শংসাপত্রের ধরন',
      verifiedCompletedBags: 'যাচাইকৃত সম্পূর্ণ জব ব্যাগ',
      totalBagsHandled: 'মোট পরিচালিত জব ব্যাগ',
      fineGoldOpenBalance: 'বর্তমান বকেয়া খাঁটি সোনা',
      totalFineGoldCrafted: 'মোট যাচাইকৃত নির্মিত খাঁটি সোনা',
      cumulativeFyMajuri: 'অর্থবর্ষে অর্জিত মোট মজুরি',
      dpdpConsentHash: 'DPDP সম্মতি হ্যাশ (SHA-256)',
      dpdpAuditNote: 'DPDP আইন 2023-এর অধীনে কারিগরের ভয়েস-সম্মতি সহ জারি করা পোর্টেবল রেকর্ড।',
      exportedAt: 'শংসাপত্র জারির তারিখ',
      zeroFeeGuarantee: '₹0 চিরকালের জন্য — বিনামূল্যে কারিগর পোর্টাল',
      openCertificateButton: 'কাজের ইতিহাস শংসাপত্র',
      printPdfButton: 'প্রিন্ট / পিডিএফ সংরক্ষণ',
      closeButton: 'বন্ধ করুন',
    },
  },

  kn: {
    banner: {
      title: '₹0 ಶಾಶ್ವತವಾಗಿ — ಉಚಿತ ಕಾರಿಗರ್ ಪೋರ್ಟಲ್',
      subtitle: 'ನಿಮ್ಮ ಚಿನ್ನದ ಖಾತೆ, ವಾಯ್ಸ್-ಒಟಿಪಿ ಅನುಮೋದನೆ ಮತ್ತು ಕೆಲಸದ ಇತಿಹಾಸ ಪ್ರಮಾಣಪತ್ರ ಯಾವಾಗಲೂ ಉಚಿತ.',
      zeroFeeBadge: '₹0 ಕಾರಿಗರ್ ಶುಲ್ಕ',
      languageLabel: 'ಭಾಷೆ',
    },
    balances: {
      fineGoldOpenBalance: 'ಬಾಕಿ ಇರುವ ಶುದ್ಧ ಚಿನ್ನ',
      totalFineGoldIssued: 'ಒಟ್ಟು ನೀಡಿದ ಶುದ್ಧ ಚಿನ್ನ',
      totalFineGoldCrafted: 'ಒಟ್ಟು ಪರಿಶೀಲಿಸಿದ ತಯಾರಿಸಿದ ಶುದ್ಧ ಚಿನ್ನ',
      cumulativeFyMajuri: 'ಆರ್ಥಿಕ ವರ್ಷದ ಒಟ್ಟು ಮಜೂರಿ',
      gramsUnit: 'ಗ್ರಾಂ',
    },
    complianceBadges: {
      panVerified: 'ಪ್ಯಾನ್ ಪರಿಶೀಲಿಸಲಾಗಿದೆ (ವಿಭಾಗ 194C)',
      panMissing: 'ಪ್ಯಾನ್ ಲಿಂಕ್ ಆಗಿಲ್ಲ (ವಿಭಾಗ 397 / ಹಿಂದಿನ 206AA — 20% ಟಿಡಿಎಸ್ ಅಪಾಯ)',
      gstRegistered: 'ಜಿಎಸ್‌ಟಿ ನೋಂದಾಯಿತ',
      gstUnregistered: 'ನೋಂದಾಯಿತವಲ್ಲದ ಕಾರಿಗರ್',
      noRcmBadge: 'ವಿಭಾಗ 9(4) RCM ಇಲ್ಲ',
      noRcmHint: 'ನೋಂದಾಯಿತವಲ್ಲದ ಕಾರಿಗರ್ ಜಾಬ್-ವರ್ಕ್‌ಗೆ ಪ್ರಧಾನ ಆಭರಣಕಾರರಿಗೆ ರಿವರ್ಸ್-ಚಾರ್ಜ್ ಜಿಎಸ್‌ಟಿ ಅನ್ವಯಿಸುವುದಿಲ್ಲ.',
    },
    statuses: {
      OPEN: 'ತೆರೆದಿದೆ (ಪ್ರಗತಿಯಲ್ಲಿದೆ)',
      PAUSED_ANOMALY: 'ತಡೆಹಿಡಿಯಲಾಗಿದೆ — ವ್ಯತ್ಯಾಸ ಪರಿಶೀಲನೆ',
      DOOT_VERIFIED: 'ದೂತರಿಂದ ಪರಿಶೀಲಿಸಲಾಗಿದೆ',
      AWAITING_VOICE_OTP: 'ವಾಯ್ಸ್-ಒಟಿಪಿ ನಿರೀಕ್ಷೆಯಲ್ಲಿದೆ',
      SETTLED: 'ಇತ್ಯರ್ಥ ಮತ್ತು ಪಾವತಿ ಪೂರ್ಣ',
    },
    jobBag: {
      sectionTitle: 'ನನ್ನ ಜಾಬ್ ಬ್ಯಾಗ್‌ಗಳು ಮತ್ತು ಇತ್ಯರ್ಥಗಳು',
      emptyState: 'ಇನ್ನೂ ಯಾವುದೇ ಜಾಬ್ ಬ್ಯಾಗ್ ಹಂಚಿಕೆಯಾಗಿಲ್ಲ.',
      bagId: 'ಜಾಬ್ ಬ್ಯಾಗ್ ಐಡಿ',
      challanNo: 'ನಿಯಮ 55 ಚಲನ್',
      category: 'ಆಭರಣ ವರ್ಗ',
      issuedGross: 'ನೀಡಿದ ಒಟ್ಟು ತೂಕ',
      issuedTouch: 'ನೀಡಿದ ಟಚ್',
      issuedFine: 'ನೀಡಿದ ಶುದ್ಧ ಚಿನ್ನ',
      returnedGross: 'ಹಿಂತಿರುಗಿಸಿದ ಒಟ್ಟು ತೂಕ',
      returnedTouch: 'ಹಿಂತಿರುಗಿಸಿದ ಟಚ್',
      dueDate: 'ಅಂತಿಮ ದಿನಾಂಕ',
      dootCaseToken: 'ದೂತ್ ಕೇಸ್ ಟೋಕನ್',
      majuriBill: 'ಮಜೂರಿ ಬಿಲ್',
      tdsDeducted: 'ಟಿಡಿಎಸ್ ಕಡಿತ',
      netCashPayable: 'ನಿವ್ವಳ ಪಾವತಿ ಮೊತ್ತ',
    },
    audio: {
      listenButton: 'ಖಾತೆ ಕೇಳಿ',
      stopButton: 'ಧ್ವನಿ ನಿಲ್ಲಿಸಿ',
      playingSarvam: 'ಸರ್ವಂ ಬುಲ್‌ಬುಲ್ ಧ್ವನಿ ಪ್ಲೇ ಆಗುತ್ತಿದೆ',
      playingBrowserFallback: 'ಬ್ರೌಸರ್ ಧ್ವನಿ ಪ್ಲೇ ಆಗುತ್ತಿದೆ',
      ttsUnsupported: 'ಈ ಸಾಧನದಲ್ಲಿ ಧ್ವನಿ ಪ್ಲೇಬ್ಯಾಕ್ ಲಭ್ಯವಿಲ್ಲ',
    },
    voiceOtp: {
      sectionTitle: 'ದ್ವಿಪಕ್ಷೀಯ ವಾಯ್ಸ್-ಒಟಿಪಿ ಅನುಮೋದನೆ',
      promptInstruction: 'ಯುಪಿಐ ಮಜೂರಿ ಪಡೆಯುವ ಮೊದಲು ಹೇಳಿದ ವಾಯ್ಸ್-ಒಟಿಪಿ ದೃಢೀಕರಿಸಿ.',
      otpInputLabel: 'ಹೇಳಿದ ವಾಯ್ಸ್-ಒಟಿಪಿ',
      otpPlaceholder: '6 ಅಂಕಿಗಳ ವಾಯ್ಸ್-ಒಟಿಪಿ ನಮೂದಿಸಿ',
      approveButton: 'ಅನುಮೋದಿಸಿ ಮತ್ತು ಯುಪಿಐ ಮಜೂರಿ ಪಡೆಯಿರಿ',
      approvingButton: 'ವಾಯ್ಸ್-ಒಟಿಪಿ ಪರಿಶೀಲಿಸಲಾಗುತ್ತಿದೆ...',
      verifiedBadge: 'ವಾಯ್ಸ್-ಒಟಿಪಿ ಪರಿಶೀಲಿಸಲಾಗಿದೆ',
      invalidOtpError: 'ತಪ್ಪಾದ ವಾಯ್ಸ್-ಒಟಿಪಿ. ದಯವಿಟ್ಟು ಹೇಳಿದ ಕೋಡ್ ಅನ್ನು ಮತ್ತೆ ಪರಿಶೀಲಿಸಿ.',
      dualPartyGuarantee: 'ನಿಮ್ಮ ವಾಯ್ಸ್-ಒಟಿಪಿ ಒಪ್ಪಿಗೆಯಿಲ್ಲದೆ ಯಾವುದೇ ಇತ್ಯರ್ಥ ಮುಕ್ತಾಯಗೊಳ್ಳುವುದಿಲ್ಲ.',
    },
    upiReceipt: {
      header: 'ಯುಪಿಐ ಮಜೂರಿ ಪಾವತಿ ರಶೀದಿ',
      testModeBadge: 'ರೇಜರ್‌ಪೇಎಕ್ಸ್ ಟೆಸ್ಟ್ ಮೋಡ್',
      payoutId: 'ಪೇಔಟ್ ಐಡಿ',
      utrNumber: 'ಯುಪಿಐ ಯುಟಿಆರ್ ಉಲ್ಲೇಖ',
      paymentMode: 'ಪಾವತಿ ವಿಧಾನ',
      netCredited: 'ಜಮಾ ಆದ ನಿವ್ವಳ ಮೊತ್ತ',
      processedAt: 'ಪ್ರಕ್ರಿಯೆ ಸಮಯ',
      whatsappDispatched: 'ವಾಟ್ಸಾಪ್‌ನಲ್ಲಿ ಸ್ಥಳೀಯ ಭಾಷೆಯ ರಶೀದಿ ಕಳುಹಿಸಲಾಗಿದೆ',
      statusProcessed: 'ಪೂರ್ಣಗೊಂಡಿದೆ',
    },
    certificate: {
      headerTitle: 'ಪೋರ್ಟಬಲ್ ಕಾರಿಗರ್ ಕೆಲಸದ ಇತಿಹಾಸ ಪ್ರಮಾಣಪತ್ರ',
      headerSubtitle: 'ಪರಿಶೀಲಿಸಿದ ಡಿಜಿಟಲ್ ಚಿನ್ನದ ಕರಕುಶಲತೆ ಮತ್ತು ಆದಾಯ ಪ್ರಮಾಣಪತ್ರ',
      artisanName: 'ಕಾರಿಗರ್ ಹೆಸರು',
      artisanId: 'ಕಾರಿಗರ್ ಐಡಿ',
      credentialType: 'ಪ್ರಮಾಣಪತ್ರದ ಪ್ರಕಾರ',
      verifiedCompletedBags: 'ಪರಿಶೀಲಿಸಿದ ಪೂರ್ಣಗೊಂಡ ಜಾಬ್ ಬ್ಯಾಗ್‌ಗಳು',
      totalBagsHandled: 'ನಿರ್ವಹಿಸಿದ ಒಟ್ಟು ಜಾಬ್ ಬ್ಯಾಗ್‌ಗಳು',
      fineGoldOpenBalance: 'ಪ್ರಸ್ತುತ ಬಾಕಿ ಶುದ್ಧ ಚಿನ್ನ',
      totalFineGoldCrafted: 'ಒಟ್ಟು ಪರಿಶೀಲಿಸಿದ ತಯಾರಿಸಿದ ಶುದ್ಧ ಚಿನ್ನ',
      cumulativeFyMajuri: 'ಆರ್ಥಿಕ ವರ್ಷದಲ್ಲಿ ಗಳಿಸಿದ ಒಟ್ಟು ಮಜೂರಿ',
      dpdpConsentHash: 'DPDP ಒಪ್ಪಿಗೆ ಹ್ಯಾಶ್ (SHA-256)',
      dpdpAuditNote: 'DPDP ಕಾಯಿದೆ 2023 ಅಡಿಯಲ್ಲಿ ಕಾರಿಗರ್ ಧ್ವನಿ-ಒಪ್ಪಿಗೆಯೊಂದಿಗೆ ನೀಡಲಾದ ಪೋರ್ಟಬಲ್ ದಾಖಲೆ.',
      exportedAt: 'ಪ್ರಮಾಣಪತ್ರ ನೀಡಿದ ದಿನಾಂಕ',
      zeroFeeGuarantee: '₹0 ಶಾಶ್ವತವಾಗಿ — ಉಚಿತ ಕಾರಿಗರ್ ಪೋರ್ಟಲ್',
      openCertificateButton: 'ಕೆಲಸದ ಇತಿಹಾಸ ಪ್ರಮಾಣಪತ್ರ',
      printPdfButton: 'ಪ್ರಿಂಟ್ / ಪಿಡಿಎಫ್ ಉಳಿಸಿ',
      closeButton: 'ಮುಚ್ಚಿ',
    },
  },

  te: {
    banner: {
      title: '₹0 ఎప్పటికీ — ఉచిత కారిగర్ పోర్టల్',
      subtitle: 'మీ బంగారం ఖాతా, వాయిస్-ఓటీపీ ఆమోదం మరియు పని చరిత్ర ధృవీకరణ పత్రం ఎల్లప్పుడూ ఉచితం.',
      zeroFeeBadge: '₹0 కారిగర్ రుసుము',
      languageLabel: 'భాష',
    },
    balances: {
      fineGoldOpenBalance: 'మిగిలిన శుద్ధ బంగారం (ఫైన్ గోల్డ్)',
      totalFineGoldIssued: 'మొత్తం జారీ చేసిన శుద్ధ బంగారం',
      totalFineGoldCrafted: 'మొత్తం ధృవీకరించిన శుద్ధ బంగారం తయారీ',
      cumulativeFyMajuri: 'ఆర్థిక సంవత్సర మొత్తం మజూరీ',
      gramsUnit: 'గ్రా.',
    },
    complianceBadges: {
      panVerified: 'పాన్ ధృవీకరించబడింది (సెక్షన్ 194C)',
      panMissing: 'పాన్ లింక్ కాలేదు (సెక్షన్ 397 / పూర్వ 206AA — 20% టీడీఎస్ ప్రమాదం)',
      gstRegistered: 'జీఎస్టీ నమోదిత',
      gstUnregistered: 'నమోదు కాని కారిగర్',
      noRcmBadge: 'సెక్షన్ 9(4) RCM లేదు',
      noRcmHint: 'నమోదు కాని కారిగర్ జాబ్-వర్క్‌పై ప్రధాన వ్యాపారికి రివర్స్-ఛార్జ్ జీఎస్టీ వర్తించదు.',
    },
    statuses: {
      OPEN: 'తెరిచి ఉంది (పని జరుగుతోంది)',
      PAUSED_ANOMALY: 'నిలిపివేయబడింది — వ్యత్యాస పరిశీలన',
      DOOT_VERIFIED: 'దూత్ ధృవీకరించారు',
      AWAITING_VOICE_OTP: 'వాయిస్-ఓటీపీ కోసం వేచి ఉంది',
      SETTLED: 'పరిష్కారం & చెల్లింపు పూర్తి',
    },
    jobBag: {
      sectionTitle: 'నా జాబ్ బ్యాగ్‌లు & పరిష్కారాలు',
      emptyState: 'ఇంకా ఏ జాబ్ బ్యాగ్ కేటాయించబడలేదు.',
      bagId: 'జాబ్ బ్యాగ్ ఐడీ',
      challanNo: 'రూల్ 55 చలాన్',
      category: 'ఆభరణాల వర్గం',
      issuedGross: 'జారీ చేసిన స్థూల బరువు',
      issuedTouch: 'జారీ చేసిన టచ్',
      issuedFine: 'జారీ చేసిన శుద్ధ బంగారం',
      returnedGross: 'తిరిగి ఇచ్చిన స్థూల బరువు',
      returnedTouch: 'తిరిగి ఇచ్చిన టచ్',
      dueDate: 'గడువు తేదీ',
      dootCaseToken: 'దూత్ కేస్ టోకెన్',
      majuriBill: 'మజూరీ బిల్లు',
      tdsDeducted: 'టీడీఎస్ తగ్గింపు',
      netCashPayable: 'నికర చెల్లింపు మొత్తం',
    },
    audio: {
      listenButton: 'ఖాతా వినండి',
      stopButton: 'ఆడియో ఆపండి',
      playingSarvam: 'సర్వం బుల్‌బుల్ వాయిస్ ప్లే అవుతోంది',
      playingBrowserFallback: 'బ్రౌజర్ వాయిస్ ప్లే అవుతోంది',
      ttsUnsupported: 'ఈ పరికరంలో ఆడియో ప్లేబ్యాక్ అందుబాటులో లేదు',
    },
    voiceOtp: {
      sectionTitle: 'ద్వైపాక్షిక వాయిస్-ఓటీపీ ఆమోదం',
      promptInstruction: 'యూపీఐ మజూరీ పొందే ముందు వినిపించిన వాయిస్-ఓటీపీని నిర్ధారించండి.',
      otpInputLabel: 'వినిపించిన వాయిస్-ఓటీపీ',
      otpPlaceholder: '6 అంకెల వాయిస్-ఓటీపీ నమోదు చేయండి',
      approveButton: 'ఆమోదించి యూపీఐ మజూరీ పొందండి',
      approvingButton: 'వాయిస్-ఓటీపీ ధృవీకరిస్తోంది...',
      verifiedBadge: 'వాయిస్-ఓటీపీ ధృవీకరించబడింది',
      invalidOtpError: 'తప్పు వాయిస్-ఓటీపీ. దయచేసి వినిపించిన కోడ్‌ను మళ్లీ సరిచూసుకోండి.',
      dualPartyGuarantee: 'మీ వాయిస్-ఓటీపీ సమ్మతి లేకుండా ఏ పరిష్కారమూ ముగియదు.',
    },
    upiReceipt: {
      header: 'యూపీఐ మజూరీ చెల్లింపు రసీదు',
      testModeBadge: 'రేజర్‌పేఎక్స్ టెస్ట్ మోడ్',
      payoutId: 'పేఅవుట్ ఐడీ',
      utrNumber: 'యూపీఐ యూటీఆర్ రిఫరెన్స్',
      paymentMode: 'చెల్లింపు విధానం',
      netCredited: 'జమ అయిన నికర మొత్తం',
      processedAt: 'చెల్లింపు సమయం',
      whatsappDispatched: 'వాట్సాప్‌లో మాతృభాష రసీదు పంపబడింది',
      statusProcessed: 'పూర్తయింది',
    },
    certificate: {
      headerTitle: 'పోర్టబుల్ కారిగర్ పని చరిత్ర ధృవీకరణ పత్రం',
      headerSubtitle: 'ధృవీకరించబడిన డిಜಿటల్ స్వర్ణ కళాకృతి & ఆదాయ ప్రమాణపత్రం',
      artisanName: 'కారిగర్ పేరు',
      artisanId: 'కారిగర్ ఐడీ',
      credentialType: 'ధృవీకరణ రకం',
      verifiedCompletedBags: 'ధృవీకరించిన పూర్తయిన జాబ్ బ్యాగ్‌లు',
      totalBagsHandled: 'మొత్తం నిర్వహించిన జాబ్ బ్యాగ్‌లు',
      fineGoldOpenBalance: 'ప్రస్తుత బకాయి శుద్ధ బంగారం',
      totalFineGoldCrafted: 'మొత్తం ధృవీకరించిన శుద్ధ బంగారం తయారీ',
      cumulativeFyMajuri: 'ఆర్థిక సంవత్సరంలో ఆర్జించిన మొత్తం మజూరీ',
      dpdpConsentHash: 'DPDP సమ్మతి హ్యాష్ (SHA-256)',
      dpdpAuditNote: 'DPDP చట్టం 2023 ప్రకారం కారిగర్ వాయిస్-సమ్మతితో జారీ చేసిన పోర్టబుల్ రికార్డు.',
      exportedAt: 'ధృవీకరణ పత్రం జారీ తేదీ',
      zeroFeeGuarantee: '₹0 ఎప్పటికీ — ఉచిత కారిగర్ పోర్టల్',
      openCertificateButton: 'పని చరిత్ర ధృవీకరణ పత్రం',
      printPdfButton: 'ప్రింట్ / పీడీఎఫ్ సేవ్ చేయండి',
      closeButton: 'మూసివేయండి',
    },
  },
};

export function normalizeKarigarLang(input?: string | null): KarigarLang {
  const shortCode = (input || 'hi').trim().toLowerCase().split('-')[0];
  if (
    shortCode === 'hi' ||
    shortCode === 'bn' ||
    shortCode === 'kn' ||
    shortCode === 'te' ||
    shortCode === 'en'
  ) {
    return shortCode;
  }
  return 'hi';
}

export function getKarigarStrings(lang?: string | null): KarigarStrings {
  return KARIGAR_STRINGS[normalizeKarigarLang(lang)];
}

export function getJobBagStatusLabel(
  status: string,
  lang?: string | null
): string {
  const strings = getKarigarStrings(lang);
  const key = status as JobBagStatusKey;
  return strings.statuses[key] ?? status;
}

export function getBcp47ForLang(lang: KarigarLang): string {
  const match = KARIGAR_LANGUAGE_OPTIONS.find((item) => item.code === lang);
  return match ? match.bcp47 : 'hi-IN';
}