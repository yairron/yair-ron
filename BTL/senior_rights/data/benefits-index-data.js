// נתוני העמוד benefits-index.html (ריכוז קצבאות ותשלומים).
// סכומים נקראים מ-nii-constants.json דרך c()/n() — אין לכתוב כאן מספר קשיח של ביטוח לאומי.
// הוחלף 12.12.2026 את data/benefits-index.json (טקסט קבוע שהתיישן).
const BENEFITS_INDEX_DATA = {
    lastUpdate: "2026-12-12",
    categories: function (nii) {
        const v = k => (nii[k] ? nii[k].value : null);
        const c = k => { const x = v(k); return x === null ? '—' : x.toLocaleString('he-IL', { maximumFractionDigits: 2 }); };
        const n = k => { const x = v(k); return x === null ? '—' : String(x); };
        return [
            {
                id: "seniors", title: "א. אזרחים ותיקים ושאירים", icon: "🧓",
                items: [
                    {
                        id: 1,
                        name: "קצבת אזרח ותיק (זקנה)",
                        url: "https://www.btl.gov.il/benefits/old_age/Pages/default.aspx",
                        audience: "תושבי ישראל שהגיעו לגיל פרישה ועומדים בתנאי תושבות וביטוח.",
                        criteria: [
                            "גיל פרישה: נשים 62-65 (לפי תאריך לידה), גברים 67",
                            "גיל זכאות מוחלטת: 70 (ללא מבחן הכנסות)",
                            "תושבות: תושב ישראל עם מרכז חיים בישראל",
                            "תקופת אכשרה - נשים נשואות: 12 שנים או 5 שנים מתוך 10 האחרונות",
                            "תקופת אכשרה - גברים/נשים לא נשואות: 60 חודשים מתוך 10 האחרונות או 144 חודשים סה״כ",
                            `מבחן הכנסות (לגילאי 62-70): הכנסה עד ${c('income_test_single_full')} ש״ח - קצבה חלקית`,
                            `מבחן הכנסות: הכנסה מעל ${c('income_test_single_partial')} ש״ח - אין זכאות`
                        ],
                        amounts: [
                            `קצבה בסיסית: ${c('pension_single_basic')} ש״ח לחודש`
                        ]
                    },
                    {
                        id: 2,
                        name: "תוספת ותק",
                        url: "https://www.btl.gov.il/benefits/old_age/Shum/Pages/Tosafot.aspx",
                        audience: "אזרחים ותיקים עם שנות ביטוח רבות מעבר למינימום הנדרש.",
                        criteria: [
                            "2% לכל שנת ביטוח שנת ביטוח החל מהשנה הראשונה.",
                            "תוספת מקסימלית: 50% (=25 שנות ביטוח נוספות)"
                        ],
                        amounts: []
                    },
                    {
                        id: 3,
                        name: "תוספת דחיית קצבה",
                        url: "https://www.btl.gov.il/benefits/old_age/Pages/t-dchiyatkitsba.aspx",
                        audience: "מי שדחה קבלת קצבת זקנה והמשיך לעבוד מעבר לגיל הזכאות.",
                        criteria: [],
                        amounts: [
                            "5% לכל 12 חודשים של דחייה"
                        ]
                    },
                    {
                        id: 4,
                        name: "תוספת תלויים לאזרח ותיק",
                        url: "https://www.btl.gov.il/benefits/old_age/Pages/%D7%AA%D7%95%D7%A1%D7%A4%D7%AA%20%D7%91%D7%A2%D7%93%20%D7%91%D7%9F%20%D7%96%D7%95%D7%92%20%D7%95%D7%99%D7%9C%D7%93%D7%99%D7%9D.aspx",
                        audience: "אזרח ותיק שיש לו בן/בת זוג או ילדים תלויים.",
                        criteria: [
                            "בן/בת זוג: תוספת לפי הכנסותיו/ה",
                            "ילדים: עד גיל 18 (או 24 בשירות צבאי/לאומי)"
                        ],
                        amounts: []
                    },
                    {
                        id: 5,
                        name: "השלמת הכנסה לאזרח ותיק",
                        url: "https://www.btl.gov.il/benefits/old_age/hashHachZ/Pages/default.aspx",
                        audience: "אזרחים ותיקים עם הכנסות נמוכות מתחת לתקרות שנקבעו.",
                        criteria: [
                            "נועדה להבטיח הכנסה מינימלית",
                            "משולמת במסגרת הבטחת הכנסה"
                        ],
                        amounts: []
                    },
                    {
                        id: 6,
                        name: "קצבת שאירים",
                        url: "https://www.btl.gov.il/benefits/Survivors_%20Insurance/Pages/default.aspx",
                        audience: "אלמנות, אלמנים ויתומים של מבוטחים שנפטרו.",
                        criteria: [
                            "הנפטר היה תושב ישראל בעת פטירתו",
                            "הנפטר היה מבוטח בביטוח שאירים",
                            "תקופת אכשרה: 60 חודשים ב-10 שנים האחרונות, או 144 חודשים סך הכל",
                            "הגשת תביעה: לא יאוחר מ-12 חודשים מיום הפטירה",
                            "אלמן ללא ילדים: זכאות מותנית במבחן הכנסות",
                            "יתום: עד גיל 18 (או עד 24 בתנאים מסוימים)"
                        ],
                        amounts: [
                            `אלמנה/אלמן גיל 40-50 ללא ילדים: ${c('survivors_widow_40_49')} ש״ח`,
                            `אלמנה/אלמן גיל 50+ ללא ילדים: ${c('survivors_widow_over50')} ש״ח`,
                            `ילד שאיר: ${c('survivors_orphan')} ש״ח`,
                            `ילד שאיר בודד: ${c('survivors_orphan_single')} ש״ח`,
                            "תוספת ותק: 2% לכל שנת ביטוח מעבר ל-10 שנים (עד 50%)"
                        ]
                    },
                    {
                        id: 7,
                        name: "השלמת הכנסה לשאירים",
                        url: "https://www.btl.gov.il/benefits/Survivors_%20Insurance/Pages/default.aspx",
                        audience: "שאירים עם הכנסות נמוכות.",
                        criteria: [
                            "נועדה להבטיח הכנסה מינימלית לשאירים",
                            "משולמת במסגרת הבטחת הכנסה"
                        ],
                        amounts: []
                    },
                    {
                        id: 8,
                        name: "מענק פטירה",
                        url: "https://www.btl.gov.il/benefits/Survivors_%20Insurance/Pages/%D7%9E%D7%A2%D7%A0%D7%A7%20%D7%A4%D7%98%D7%99%D7%A8%D7%94.aspx",
                        audience: "בן/בת זוג או מי שטיפל בנפטר בסמוך לפטירה.",
                        criteria: [
                            "הנפטר היה מבוטח או קיבל קצבה מביטוח לאומי",
                            "מטרה: השתתפות בהוצאות הקבורה",
                            "תשלום: חד-פעמי"
                        ],
                        amounts: []
                    }
                ]
            },
            {
                id: "disability", title: "ב. נכות, סיעוד ותפקוד", icon: "♿",
                items: [
                    {
                        id: 9,
                        name: "קצבת נכות כללית",
                        url: "https://www.btl.gov.il/benefits/Disability/Pages/default.aspx",
                        audience: "תושבים בגיל עבודה עם נכות רפואית ואובדן כושר השתכרות.",
                        criteria: [
                            "גיל: 18 עד 12 חודשים אחרי גיל פרישה",
                            "תושבות: תושב ישראל",
                            `מבחן הכנסות: לא עובד או הכנסה מעבודה מתחת ל-${c('disability_work_start_ceiling')} ש״ח ל-90 יום`,
                            "נכות רפואית: 60%+ או 40%+ עם מספר ליקויים (אחד 25%+)",
                            "אובדן כושר השתכרות: 50%+ (דרגות: 60%, 65%, 74%, 75%, 100%)"
                        ],
                        amounts: [
                            `דרגה 75-100%: ${c('disability_full')} ש״ח`,
                            `דרגה 74%: ${c('disability_74')} ש״ח`,
                            `דרגה 65%: ${c('disability_65')} ש״ח`,
                            `דרגה 60%: ${c('disability_60')} ש״ח`
                        ]
                    },
                    {
                        id: 10,
                        name: "תוספת תלויים לנכה",
                        url: "https://www.btl.gov.il/benefits/Disability/Pages/%D7%A9%D7%99%D7%A2%D7%95%D7%A8%D7%99%20%D7%94%D7%A7%D7%A6%D7%91%D7%94.aspx",
                        audience: "נכים המקבלים קצבת נכות כללית ויש להם בן/בת זוג או ילדים תלויים.",
                        criteria: [
                            "קבלת קצבת נכות כללית",
                            "בן/בת זוג: אם הכנסותיו/ה מתחת לתקרה",
                            "ילדים: עד גיל 18 (או 24 בשירות צבאי/לאומי)",
                            "תוספת משולמת עבור עד 2 ילדים"
                        ],
                        amounts: [
                            "עבור כל ילד: 40% מהקצבה הבסיסית"
                        ]
                    },
                    {
                        id: 11,
                        name: "מענק נכות (חד-פעמי)",
                        url: "https://www.btl.gov.il/benefits/Disability/Pages/default.aspx",
                        audience: "נכים עם אחוזי נכות שאינם מזכים בקצבה חודשית.",
                        criteria: [
                            "נכות רפואית בין 40%-59%",
                            "אובדן כושר השתכרות מתחת ל-50%",
                            "תשלום: מענק חד-פעמי (לא קצבה חודשית)"
                        ],
                        amounts: []
                    },
                    {
                        id: 12,
                        name: "קצבת שירותים מיוחדים (שר״מ)",
                        url: "https://www.btl.gov.il/benefits/Attendance_Allowance/Pages/default.aspx",
                        audience: "נכים הזקוקים לעזרה משמעותית בפעולות יומיומיות או להשגחה מתמדת.",
                        criteria: [
                            "מקבלי נכות כללית עם 60%+ נכות רפואית",
                            "או: 75%+ נכות רפואית גם ללא קצבת נכות",
                            "תלות גבוהה בעזרה בפעולות יומיום",
                            "לא שוהים במוסד רפואי/סיעודי"
                        ],
                        amounts: [
                            `50%: ${c('special_services_50')} ש״ח`,
                            `112%: ${c('special_services_112')} ש״ח`,
                            `188%: ${c('special_services_188')} ש״ח`,
                            `235%: ${c('special_services_235')} ש״ח`,
                            `תוספת למונשם: ${c('special_services_ventilated')} ש״ח`
                        ]
                    },
                    {
                        id: 13,
                        name: "גמלת סיעוד",
                        url: "https://www.btl.gov.il/benefits/Long_Term_Care/Pages/default.aspx",
                        audience: "אזרחים ותיקים עם ירידה תפקודית הזקוקים לעזרה בבית.",
                        criteria: [
                            "גיל: גיל פרישה",
                            "מגורים: בבית או דיור מוגן (לא מוסד)",
                            "תלות: בפעולות יומיומיות או צורך בהשגחה"
                        ],
                        amounts: [
                            "רמה 1: 9 שעות שבועיות",
                            "רמה 2: 13 שעות",
                            "רמה 3: 17 שעות",
                            "רמה 4: 21 שעות",
                            "רמה 5: 26 שעות",
                            "רמה 6: 30 שעות"
                        ],
                        notes: "אפשרויות: טיפול אישי בבית, שירותים נוספים (מרכז יום, מוצרי ספיגה), תשלום כספי, או שילוב"
                    },
                    {
                        id: 14,
                        name: "תשלום כספי בגמלת סיעוד",
                        url: "https://www.btl.gov.il/benefits/Long_Term_Care/Pages/default.aspx",
                        audience: "מקבלי סיעוד שבחרו בכסף במקום שירותים (בכפוף לתנאים).",
                        criteria: [
                            "זכאי לגמלת סיעוד",
                            "בחירה בתשלום כספי (במקום שירותים)",
                            "תנאים: הכנסה מתחת לתקרה מסוימת"
                        ],
                        amounts: []
                    }
                ]
            },
            {
                id: "mobility", title: "ג. ניידות", icon: "🚗",
                items: [
                    {
                        id: 15,
                        name: "קצבת ניידות",
                        url: "https://www.btl.gov.il/benefits/Mobility/Pages/default.aspx",
                        audience: "אנשים עם ליקוי ברגליים המוכר ע״י משרד הבריאות.",
                        criteria: [
                            "גיל: 3 שנים עד גיל פרישה",
                            "תושב ישראל בארץ",
                            "בעלי רכב ורישיון: 40%+ מוגבלות בניידות",
                            "בעלי רכב ללא רישיון: 60%+ מוגבלות",
                            `ללא רכב, עובד: 80%+ מוגבלות והכנסה מעבודה מעל ${c('mobility_no_car_earner_min_income')} ש״ח (או חייל בשירות חובה)`,
                            "ללא רכב, לא עובד: מקבל קצבת שירותים מיוחדים ו-100% מוגבלות בניידות (או זקוק לכיסא גלגלים)"
                        ],
                        amounts: [],
                        notes: "זכויות נוספות: קצבה חודשית, הלוואה לרכב, מענק רכב, השתתפות בהוצאות רכב, פטור ממס רכב, תו נכה"
                    },
                    {
                        id: 16,
                        name: "הלוואה עומדת לרכב",
                        url: "https://www.btl.gov.il/benefits/Mobility/Pages/default.aspx",
                        audience: "זכאי ניידות לצורך רכישת רכב מותאם.",
                        criteria: [
                            "קבלת קצבת ניידות",
                            "רכישת רכב או החלפת רכב",
                            "הלוואה בתנאים מיוחדים"
                        ],
                        amounts: []
                    },
                    {
                        id: 17,
                        name: "מענק לרכישת רכב",
                        url: "https://www.btl.gov.il/benefits/Mobility/Pages/default.aspx",
                        audience: "זכאי ניידות ללא יכולת מימון עצמית.",
                        criteria: [
                            "נכות גבוהה בניידות",
                            "מבחן הכנסות",
                            "מענק חד-פעמי לרכישת רכב"
                        ],
                        amounts: []
                    },
                    {
                        id: 18,
                        name: "השתתפות בהוצאות רכב",
                        url: "https://www.btl.gov.il/benefits/Mobility/Pages/default.aspx",
                        audience: "זכאי ניידות המחזיקים רכב בפועל.",
                        criteria: [],
                        amounts: [
                            "סכום חודשי להוצאות רכב: דלק, ביטוח, אחזקה"
                        ]
                    }
                ]
            },
            {
                id: "income", title: "ד. הכנסה, עבודה ואבטלה", icon: "💼",
                items: [
                    {
                        id: 19,
                        name: "הבטחת הכנסה",
                        url: "https://www.btl.gov.il/benefits/Income_support/Pages/default.aspx",
                        audience: "תושבים בגיל עבודה ללא הכנסה מספקת.",
                        criteria: [
                            "גיל: 20+ (מקרים מיוחדים מ-18)",
                            "תושבות קבועה: 24+ חודשים רצופים",
                            "הכנסה מתחת לסף שנקבע",
                            "רישום בשירות התעסוקה (אם לא עובד)"
                        ],
                        amounts: [
                            `גיל 25–54 (סכום מרבי): יחיד ${c('income_support_25_54_single')}, בני זוג ${c('income_support_25_54_couple')}, זוג + ילד ${c('income_support_25_54_couple_1child')}, זוג + 2 ילדים ויותר ${c('income_support_25_54_couple_2children')}, הורה יחיד + ילד ${c('income_support_25_54_single_parent_1child')}, הורה יחיד + 2 ילדים ויותר ${c('income_support_25_54_single_parent_2children')} ש״ח`,
                            `גיל 55 עד גיל פרישה (סכום מרבי): יחיד ${c('income_support_55_retirement_single')}, בני זוג ${c('income_support_55_retirement_couple')}, זוג + ילד ${c('income_support_55_retirement_couple_1child')}, זוג + 2 ילדים ויותר ${c('income_support_55_retirement_couple_2children')}, הורה יחיד + ילד ${c('income_support_55_retirement_single_parent_1child')}, הורה יחיד + 2 ילדים ויותר ${c('income_support_55_retirement_single_parent_2children')} ש״ח`,
                            `גיל 20–24 שמתייצב בשירות התעסוקה: יחיד ${c('income_support_20_24_jobseeker_single')}, בני זוג ${c('income_support_20_24_jobseeker_couple')} ש״ח (עם ילדים, או פטור מהתייצבות — כמו גיל 25–54)`,
                            "תשלום: ב-12 לחודש עבור חודש קודם"
                        ]
                    },
                    {
                        id: 20,
                        name: "השלמת הכנסה (למי שעובד)",
                        url: "https://www.btl.gov.il/benefits/Income_support/Pages/default.aspx",
                        audience: "עובדים עם שכר נמוך מאוד.",
                        criteria: [
                            "עובד אך ההכנסה נמוכה מהסף",
                            "משלים את ההכנסה להבטחת מינימום"
                        ],
                        amounts: []
                    },
                    {
                        id: 21,
                        name: "דמי אבטלה",
                        url: "https://www.btl.gov.il/benefits/unemployment/Pages/default.aspx",
                        audience: "עובדים שכירים שפוטרו או סיימו עבודה ועומדים בתנאי אכשרה.",
                        criteria: [
                            "גיל: 20-67 (יוצאי צבא מ-18)",
                            "תקופת אכשרה: 12 חודשים מתוך 18 האחרונים (או 6 חודשים ל-85% תשלום)",
                            "רישום בשירות התעסוקה - חובה!"
                        ],
                        amounts: [
                            `עד גיל 25: ${n('unemployment_max_days_under25_upto2')} ימים (3 תלויים ויותר: ${n('unemployment_max_days_under25_3plus')})`,
                            `גיל 25–28: ${n('unemployment_max_days_25_28_upto2')} ימים (3 תלויים ויותר: ${n('unemployment_max_days_25_28_3plus')})`,
                            `גיל 28–35: ${n('unemployment_max_days_28_35_upto2')} ימים (3 תלויים ויותר: ${n('unemployment_max_days_28_35_3plus')})`,
                            `גיל 35–45: ${n('unemployment_max_days_35_45_upto2')} ימים (3 תלויים ויותר: ${n('unemployment_max_days_35_45_3plus')})`,
                            `גיל 45 ומעלה: ${n('unemployment_max_days_45plus')} ימים`,
                            `נשים בגיל 57–67 ילידות 1960 ואילך: עד ${n('unemployment_max_days_women_57_67')} ימים`
                        ]
                    },
                    {
                        id: 22,
                        name: "גמלת הבטחת הכנסה לנכה",
                        url: "https://www.btl.gov.il/benefits/Income_support/Pages/default.aspx",
                        audience: "נכים שאינם זכאים לנכות כללית אך אין להם הכנסה.",
                        criteria: [
                            "נכות רפואית שאינה מזכה בקצבת נכות כללית",
                            "הכנסה נמוכה מהסף",
                            "משולמת במסגרת הבטחת הכנסה"
                        ],
                        amounts: []
                    }
                ]
            },
            {
                id: "work-injury", title: "ה. נפגעי עבודה ותאונות", icon: "🏥",
                items: [
                    {
                        id: 23,
                        name: "דמי פגיעה בעבודה",
                        url: "https://www.btl.gov.il/benefits/work_injury/Pages/default.aspx",
                        audience: "עובדים שנפגעו בעבודה או בדרך אליה.",
                        criteria: [
                            "פגיעה בעבודה: תאונה או מחלת מקצוע",
                            "היעדרות מעבודה: מעל יומיים",
                            "תקופה מקסימלית: 91 יום"
                        ],
                        amounts: [
                            "75% מהשכר היומי",
                            "שכירים: 9 ימים ראשונים על חשבון המעסיק"
                        ]
                    },
                    {
                        id: 24,
                        name: "קצבת נכות מעבודה",
                        url: "https://www.btl.gov.il/benefits/Work_Injury/Work_injury_benefit/Pages/default.aspx",
                        audience: "נפגעי עבודה עם נכות קבועה.",
                        criteria: [
                            "נכות יציבה: 20%+",
                            "נכות זמנית: 9%-100%",
                            "קצבה חודשית לפי השכר ואחוז הנכות"
                        ],
                        amounts: []
                    },
                    {
                        id: 25,
                        name: "מענק נכות מעבודה",
                        url: "https://www.btl.gov.il/benefits/Work_Injury/Work_injury_benefit/Pages/default.aspx",
                        audience: "נפגעי עבודה עם נכות בשיעור נמוך יחסית.",
                        criteria: [
                            "נכות 9%-19%",
                            "תשלום חד-פעמי = קצבה חודשית × 43"
                        ],
                        amounts: []
                    },
                    {
                        id: 26,
                        name: "גמלת תלויים לנפגע עבודה שנפטר",
                        url: "https://www.btl.gov.il/benefits/Work_Injury/%D7%96%D7%9B%D7%95%D7%99%D7%95%D7%AA%20%D7%91%D7%A0%D7%99%20%D7%9E%D7%A9%D7%A4%D7%97%D7%94%20%D7%A9%D7%9C%20%D7%A0%D7%A4%D7%98%D7%A8%20%D7%9E%D7%A4%D7%92%D7%99%D7%A2%D7%94%20%D7%91%D7%A2%D7%91%D7%95%D7%93%D7%94/Pages/default.aspx",
                        audience: "בני משפחה של נפגע עבודה שנפטר.",
                        criteria: [
                            "אלמנה/אלמן, יתומים, הורים תלויים",
                            "קצבה חודשית לפי הרכב המשפחה"
                        ],
                        amounts: []
                    }
                ]
            },
            {
                id: "family", title: "ו. ילדים, הורות ומשפחה", icon: "👨‍👩‍👧",
                items: [
                    {
                        id: 27,
                        name: "קצבת ילדים",
                        url: "https://www.btl.gov.il/benefits/children/Pages/default.aspx",
                        audience: "הורים לילדים תושבי ישראל.",
                        criteria: [
                            "קצבה אוניברסלית - ללא מבחן הכנסות",
                            "הילד תושב ישראל עד גיל 18"
                        ],
                        amounts: [
                            `ילד ראשון: ${c('child_benefit_first')} ש״ח`,
                            `ילדים 2-4: ${c('child_benefit_2_4')} ש״ח לכל ילד`,
                            `ילד חמישי+: ${c('child_benefit_fifth_plus')} ש״ח`,
                            "חיסכון לכל ילד: 58 ש״ח חודשי"
                        ]
                    },
                    {
                        id: 28,
                        name: "מענק לידה",
                        url: "https://www.btl.gov.il/benefits/Pages/maanakleda.aspx",
                        audience: "יולדות תושבות ישראל.",
                        criteria: [],
                        amounts: [
                            "לידה רגילה: סכום בסיסי",
                            "תאומים: סכום מוגדל",
                            `שלישייה: ${c('birth_grant_triplets')} ש״ח`,
                            "תשלום: אוטומטי תוך חודש"
                        ]
                    },
                    {
                        id: 29,
                        name: "דמי לידה",
                        url: "https://www.btl.gov.il/benefits/maternity/Childbirth_Allowance/Pages/default.aspx",
                        audience: "נשים עובדות לאחר לידה.",
                        criteria: [
                            "הפסקת עבודה בזמן ההיריון/לידה",
                            "תקופת אכשרה: 10 חודשים מתוך 14, או 15 מתוך 22"
                        ],
                        amounts: [
                            `עד ${c('maternity_benefit_daily_max')} ש״ח ליום (סכום מרבי)`,
                            "תקופה: 15 או 8 שבועות"
                        ]
                    },
                    {
                        id: 30,
                        name: "דמי שמירת היריון",
                        url: "https://www.btl.gov.il/benefits/maternity/Risk_Pregnancy/Pages/default.aspx",
                        audience: "נשים שנבצר מהן לעבוד עקב היריון בסיכון.",
                        criteria: [
                            "הריון בסיכון: אישור רפואי",
                            "הפסקת עבודה",
                            "תקופה: עד הלידה או עד אישור לחזור לעבודה"
                        ],
                        amounts: []
                    },
                    {
                        id: 31,
                        name: "מזונות (תשלום במקום החייב)",
                        url: "https://www.btl.gov.il/benefits/Alimony/Pages/default.aspx",
                        audience: "הורה משמורן שאינו מקבל מזונות בפועל.",
                        criteria: [
                            "פסק דין למזונות",
                            "החייב אינו משלם",
                            "מבחן הכנסות"
                        ],
                        amounts: [],
                        notes: "ביטוח לאומי משלם לזוכה וגובה מהחייב"
                    }
                ]
            },
            {
                id: "disabled-children", title: "ז. ילדים עם מוגבלות", icon: "🧒",
                items: [
                    {
                        id: 32,
                        name: "גמלת ילד נכה",
                        url: "https://www.btl.gov.il/benefits/Disabled_Child/Pages/default.aspx",
                        audience: "ילדים עם מוגבלות רפואית או תפקודית משמעותית.",
                        criteria: [
                            "גיל: מלידה עד 18 שנים ו-3 חודשים",
                            "תושבות ישראל",
                            "נכות רפואית: 50%+ (או 40%+ עם מספר ליקויים)",
                            "תלות בזולת: צורך בעזרה משמעותית"
                        ],
                        amounts: [
                            `ילד עם 100% נכות: ${c('disabled_child_100')} ש״ח`,
                            `תוספת למונשם: ${c('disabled_child_ventilated')} ש״ח`
                        ]
                    }
                ]
            },
            {
                id: "special", title: "ח. אוכלוסיות מיוחדות", icon: "🕊️",
                items: [
                    {
                        id: 33,
                        name: "קצבת נפגעי פעולות איבה",
                        url: "https://www.btl.gov.il/benefits/Victims_of_Hostilities/Casualties_benefits/TgmuliNehut/Pages/default.aspx",
                        audience: "נפגעים מפעולות איבה שהוכרו.",
                        criteria: [
                            "פגיעה באירוע איבה (פיגוע, טילים, חטיפה)",
                            "אישור הרשות המאשרת במשרד הביטחון"
                        ],
                        amounts: [],
                        notes: "זכויות: טיפול רפואי חינם, תגמול טיפול רפואי (תט״ר), תגמול נכות, דיור, רכב, מלגות, שיקום"
                    },
                    {
                        id: 34,
                        name: "גמלת תלויים לנפגע איבה",
                        url: "https://www.btl.gov.il/benefits/Victims_of_Hostilities/%D7%AA%D7%92%D7%9E%D7%95%D7%9C%D7%99%D7%9D%20%D7%9C%D7%9E%D7%A9%D7%A4%D7%97%D7%95%D7%AA%20%D7%94%D7%A0%D7%A1%D7%A4%D7%99%D7%9D%20%D7%91%D7%A4%D7%A2%D7%95%D7%9C%D7%95%D7%AA%20%D7%90%D7%99%D7%91%D7%94/Pages/default.aspx",
                        audience: "משפחות של נפגע איבה שנפטר.",
                        criteria: [],
                        amounts: [
                            "תגמול חודשי",
                            "מענקים: נישואין, לידה, בר/בת מצווה",
                            "סיוע בדיור, מלגות, שיקום"
                        ]
                    },
                    {
                        id: 35,
                        name: "מענק שחרור לחיילים משוחררים",
                        url: "https://www.btl.gov.il/benefits/Demobilized_Soldier/Pages/default.aspx",
                        audience: "חיילים משוחררים משירות חובה.",
                        criteria: [],
                        amounts: [],
                        notes: "מענק זה מטופל דרך משרד הביטחון ולא דרך ביטוח לאומי"
                    }
                ]
            },
            {
                id: "grants", title: "ט. מענקים ותשלומים מיוחדים", icon: "💰",
                items: [
                    {
                        id: 36,
                        name: "מענק הסתגלות",
                        url: "https://www.btl.gov.il/benefits/old_age/Pages/default.aspx",
                        audience: "אוכלוסיות ייחודיות בתקופות מעבר (נכות, שיקום).",
                        criteria: [],
                        amounts: [],
                        notes: "סיוע בהוצאות מיוחדות בתקופת מעבר"
                    },
                    {
                        id: 37,
                        name: "מענק חד-פעמי במצוקה",
                        url: "https://www.btl.gov.il/benefits/Income_support/Pages/default.aspx",
                        audience: "מבוטחים במצב כלכלי או רפואי חריג.",
                        criteria: [
                            "מצוקה כלכלית או רפואית חריגה",
                            "בדיקה פרטנית על ידי עובד סוציאלי"
                        ],
                        amounts: []
                    },
                    {
                        id: 38,
                        name: "תשלומים רטרואקטיביים",
                        url: "https://www.btl.gov.il/benefits/Pages/default.aspx",
                        audience: "מי שהוכר בדיעבד כזכאי לקצבה.",
                        criteria: [
                            "כאשר תביעה מאושרת בדיעבד, משלם ביטוח לאומי את כל התקופה שהייתה זכאות",
                            "תקופת תשלום רטרואקטיבי משתנה לפי סוג הקצבה",
                            "חשוב להגיש תביעה מוקדם ככל הניתן"
                        ],
                        amounts: []
                    }
                ]
            }
        ];
    }
};
