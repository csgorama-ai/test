# Zlinkedin_prompts.py
import os
import re
import json
import random
import time
from Zlinkedin_config import (
    logger, MAX_COMMENT_GENERATION_ATTEMPTS, _ai_keys_used, _ai_key_stats,
    COLLEGE_HIRING_KEYWORDS, EMPLOYER_HIRING_KEYWORDS, FALLBACK_COMMENTS,
    _SELF_PROMO_COMMENT_PHRASES, _USED_KEYWORDS, SCRIPT_DIR
)
from nvidia_llm import nvidia_chat, discover_nvidia_key_files, NVIDIA_KEYS_DIR, NVIDIA_MODEL

def log_ai_provider_config():
    """Log shared NVIDIA key pool at startup (filename only, never the secret)."""
    try:
        key_files = discover_nvidia_key_files()
        names = [p.name for p in key_files]
        logger.info(f"  AI provider : NVIDIA NIM ({NVIDIA_MODEL})")
        logger.info(f"  Keys folder : {NVIDIA_KEYS_DIR}")
        logger.info(f"  Keys pool   : {len(names)} file(s) — {', '.join(names)}")
    except Exception as e:
        logger.error(f"  AI keys unavailable: {e}")


def suite_nvidia_chat(user_prompt: str, system_prompt: str | None = None, **kwargs):
    """Call NVIDIA NIM, log key to suite log, and track keys used + success/fail this run."""
    global _USED_KEYWORDS
    modified_prompt = user_prompt
    is_keyword_generation = "search operators" in user_prompt.lower() or "search phrase" in user_prompt.lower()
    
    if is_keyword_generation and _USED_KEYWORDS:
        avoid_str = ", ".join(f'"{k}"' for k in sorted(_USED_KEYWORDS))
        modified_prompt = user_prompt + f"\n\nCRITICAL: Do NOT generate or use any of the following search terms under any circumstances: {avoid_str}."

    try:
        comment, key_id = nvidia_chat(
            modified_prompt,
            system_prompt,
            log_fn=logger.info,
            **kwargs,
        )
        _ai_keys_used.add(key_id)
        # Record success for this key
        if key_id not in _ai_key_stats:
            _ai_key_stats[key_id] = {'success': 0, 'fail': 0}

        _ai_key_stats[key_id]['success'] += 1
        
        # Log cumulative NVIDIA usage directly to terminal continuously
        ai_calls = sum(stats.get('success', 0) + stats.get('fail', 0) for stats in _ai_key_stats.values())
        ai_fails = sum(stats.get('fail', 0) for stats in _ai_key_stats.values())
        logger.info(f"  NVIDIA AI Usage (Cumulative): {ai_calls - ai_fails}/{ai_calls} Successful")

    except Exception as e:
        # Try to extract key_id from error context if available
        key_id = getattr(e, 'key_id', 'unknown')
        if key_id and key_id != 'unknown':
            if key_id not in _ai_key_stats:
                _ai_key_stats[key_id] = {'success': 0, 'fail': 0}
            _ai_key_stats[key_id]['fail'] += 1
            
            # Log cumulative NVIDIA usage directly to terminal continuously
            ai_calls = sum(stats.get('success', 0) + stats.get('fail', 0) for stats in _ai_key_stats.values())
            ai_fails = sum(stats.get('fail', 0) for stats in _ai_key_stats.values())
            logger.info(f"  NVIDIA AI Usage (Cumulative): {ai_calls - ai_fails}/{ai_calls} Successful")

        raise

    if is_keyword_generation and comment:
        clean_kw = comment.strip('"\'. \n\r').lower()
        if clean_kw:
            _USED_KEYWORDS.add(clean_kw)

    return comment, key_id


def _ai_augment_keyword(base_keyword: str, context: str) -> str:
    """Use AI to slightly modify or generate a synonymous search keyword to diversify the feed."""
    prompt = f"""You are an expert at LinkedIn search operators. 
I have a base keyword/phrase I use to find posts about: {context}.
The base keyword is: "{base_keyword}"

Generate ONE slightly modified, alternative, or synonymous search phrase that will find similar but distinct posts.
Keep the search phrase broad enough to return multiple posts on LinkedIn.
Avoid abbreviations (like "hyd", "blr") or hyper-specific jargon unless they are in the base keyword.
For example, if the base is "hiring lawyers", you might suggest "looking for legal counsel" or "joining our law firm".
Output ONLY the raw search string. No quotes, no explanations, no preamble. Keep it under 5 words."""
    try:
        new_kw, _ = suite_nvidia_chat(prompt, max_tokens=20, temperature=0.8)
        new_kw = new_kw.strip('"\'. \n\r')
        if new_kw and len(new_kw) > 3:
            logger.info(f"  🧠 AI augmented keyword: '{base_keyword}' -> '{new_kw}'")
            return new_kw
    except Exception as e:
        logger.warning(f"  ⚠️ AI keyword augmentation failed: {e}")
    return base_keyword


def _parse_validation_verdict(raw: str) -> tuple[bool, str]:
    text = (raw or "").strip()
    upper = text.upper()
    if "VERDICT: PASS" in upper or upper.startswith("PASS"):
        return True, "ok"
    if "VERDICT: FAIL" in upper:
        reason = text.split("—", 1)[-1].split("-", 1)[-1].strip() if "—" in text or "FAIL" in upper else text
        return False, reason or "failed validation"
    if "FAIL" in upper:
        return False, text[:200]
    return False, f"unclear validator response: {text[:120]}"


def _rule_based_comment_check(comment: str, post_text: str) -> tuple[bool, str]:
    """Fast local checks for common bad AI comments (no API call)."""
    c = (comment or "").strip().lower()
    p = (post_text or "").strip().lower()
    if len(c) < 12:
        return False, "comment too short"
    if len(c) > 800:
        return False, "comment too long"
    if p and len(p) > 40 and c == p[: len(c)]:
        return False, "comment duplicates the post"

    post_about_self_career = any(
        kw in p for kw in (
            "starting a new role", "joined as", "new role", "excited to share that i",
            "open to work", "career update", "promotion", "new chapter",
        )
    )
    if not post_about_self_career:
        hits = [phrase for phrase in _SELF_PROMO_COMMENT_PHRASES if phrase in c]
        if hits:
            return False, f"reads like commenter's own career update, not a reply ({hits[0]})"
    return True, "ok"


def validate_linkedin_comment(comment: str, post_text: str, mode: str = "tpo", matched_acronym: str = None) -> tuple[bool, str]:
    """Check that an AI comment fits the post before posting."""
    ok, reason = _rule_based_comment_check(comment, post_text)
    if not ok:
        logger.info(f"  🧪 Comment validation (rules): FAIL — {reason}")
        return False, reason

    if matched_acronym:
        persona = f"professional peer, alumnus, researcher, or industry partner engaging with {matched_acronym}"
    else:
        persona = {
            "tpo": "TPO / placement officer",
            "advocate": "legal professional / advocate",
            "fundraising": "startup founder / operator / investor engaging on funding and fundraising",
            "edtech": "EdTech founder / educator / learning designer active on educational tech",
            "hr": "HR Leader / recruiter / people ops specialist active on human resources",
            "product": "SaaS founder / product manager / growth operator active on SaaS and product management",
            "tech_ai": "Tech Lead / software architect / AI engineer active on software system design and GenAI",
            "marketing": "Growth marketer / brand strategist / B2B marketing leader active on brand positioning and growth funnels",
            "startup_india": "Indian startup founder / angel investor / tech scout active on the Indian startup ecosystem",
            "venture_debt": "Venture debt investor / startup CFO / financial advisor active on startup finance and capital efficiency",
            "remote_staffing": "remote work advocate / recruitment consultant / outsourcing strategist active on remote staffing and project management",
            "india_startup_ecosystem": "Indian startup ecosystem expert, founder, or investor",
            "angel_founder_networks": "angel investor, startup ecosystem advocate, or founder network manager",
            "uae_gulf_startup": "Gulf/UAE startup ecosystem advocate, tech hub representative, or regional investor",
            "exit_founders": "startup founder, veteran operator, or investor engaging on exit strategies and founder stories",
            "usa_startup_media": "startup analyst, tech journalist, or startup enthusiast engaging with tech trends, media stories, and product launches",
            "usa_accelerators": "startup founder, venture builder, or accelerator alumnus discussing growth hacks, early-stage scaling, pitch advice, and fundraising",
            "top_vc_firms": "venture investor, growth strategist, or portfolio partner commenting on market trends, investment theses, and industry outlooks",
            "founder_communities": "community builder, indie hacker, or startup community manager commenting on collaboration, peer learning, product launching, and community support",
            "indian_founders_us": "Indo-American entrepreneur, cross-border investor, or global builder commenting on building cross-border startups, US-India synergies, and diaspora success stories",
            "legal": "legal analyst, corporate lawyer, or compliance expert engaging on judicial rulings, corporate governance, data privacy, and contract law",
            "placement_coordinator": "founder building placement tech, peer, or recruiter engaging with placement coordinators",
            "suneel_agarwal": "professional peer, industry colleague, or senior collaborator",
            "aled_davies": "professional peer, industry colleague, or senior collaborator",
            "jk_business_school": "academic collaborator, business school alumnus, placement officer, or management education expert",
            "school_directory": "academic collaborator, industry partner, professional peer, or management education expert",
            "hni_angel": "angel investor, HNI, early-stage investor, or venture scout engaging on start-up funding, investment strategies, or industry trends",
        }.get(mode, "LinkedIn professional")
    self_promotion_rule = "NOT generic self-promotion or the commenter's unrelated job search / career journey"
    if mode == "tpo":
        self_promotion_rule = "NOT generic self-promotion (except for the contextual mention of PlacementHub SaaS, which is expected and allowed)"

    prompt = f"""You are a strict LinkedIn comment quality checker.

Persona the comment should sound like: {persona}

Original post:
{post_text[:1200]}

Proposed comment:
{comment}

Does this comment make sense as a reply to THIS post?
PASS only if ALL are true:
- Directly relevant to the post topic (event, advice, hiring, opinion, etc.)
- {self_promotion_rule}
- NOT congratulating the commenter themselves
- Professional, grammatical, 1-4 sentences
- Sounds like a peer engaging with the post author

Reply with exactly one line:
VERDICT: PASS
or
VERDICT: FAIL — one short reason"""


    try:
        verdict, key_id = suite_nvidia_chat(
            prompt,
            max_tokens=80,
            temperature=0.1,
        )
        ok, reason = _parse_validation_verdict(verdict)
        if ok:
            logger.info(f"  🧪 Comment validation (AI, key={key_id}): PASS")
        else:
            logger.info(f"  🧪 Comment validation (AI, key={key_id}): FAIL — {reason}")
        return ok, reason
    except Exception as e:
        logger.warning(f"  ⚠️  Comment AI validation error: {e} — allowing rule-checked comment")
        return True, "validator unavailable"


def validate_linkedin_post(content: str) -> tuple[bool, str]:
    """Check that today's post draft is coherent before publishing."""
    text = (content or "").strip()
    if len(text) < 30:
        return False, "post too short"
    if len(text) > 3000:
        return False, "post too long"
    if "TODO" in text or "[insert" in text.lower() or "lorem ipsum" in text.lower():
        return False, "placeholder text detected"

    prompt = f"""You are a strict LinkedIn post quality checker.

Draft post to publish:
{text[:2000]}

Is this ready to publish on LinkedIn?
PASS only if ALL are true:
- Coherent complete thoughts (not fragments or bullet stubs without context)
- Professional tone appropriate for LinkedIn feed
- No obvious placeholders, broken sentences, or nonsense
- Reads like intentional content, not a template accident

Reply with exactly one line:
VERDICT: PASS
or
VERDICT: FAIL — one short reason"""

    try:
        verdict, key_id = suite_nvidia_chat(
            prompt,
            max_tokens=80,
            temperature=0.1,
        )
        ok, reason = _parse_validation_verdict(verdict)
        if ok:
            logger.info(f"  🧪 Post validation (AI, key={key_id}): PASS")
        else:
            logger.info(f"  🧪 Post validation (AI, key={key_id}): FAIL — {reason}")
        return ok, reason
    except Exception as e:
        logger.warning(f"  ⚠️  Post AI validation error: {e} — skipping publish")
        return False, f"validator unavailable: {e}"


# ==================== WINDOW DETECTION (Z.py-style) ====================

_WM_CLOSE = 0x0010



def is_employer_hiring_post(post_text):
    lower = post_text.lower()
    return any(kw in lower for kw in EMPLOYER_HIRING_KEYWORDS)

def is_college_hiring_post(post_text):
    lower = post_text.lower()
    return any(kw in lower for kw in COLLEGE_HIRING_KEYWORDS)

# Keep old name as alias so any remaining references don't break
def is_hiring_post(post_text):
    return is_employer_hiring_post(post_text) or is_college_hiring_post(post_text)


def _build_institute_comment_prompt(post_text, matched_acronym, hiring_base=None, add_placementhub=False):
    """Build the AI prompt for institute-specific comment generation on any topic."""
    if hiring_base:
        placementhub_instruction = ""
        if add_placementhub:
            placementhub_instruction = (
                "\nAdditionally, you MUST append a final sentence drafting the following message/intent in a natural, polite, and contextual way (vary the wording/drafting each time):\n"
                "'I want to refer a SaaS product, that I am mentoring, it is PlacementHub , it brings students, colleges and employers to a common platform where all campus hiring events can be conducted e.g. Campus Placement Drives and would like to arrange a discussion with Product team, to gather inputs on features and potential, are you available sometime'\n"
                "Total length should be 2-3 sentences."
            )
        else:
            placementhub_instruction = "Keep it 1-2 sentences."

        return f"""You are a professional peer, alumnus, researcher, or industry partner engaging with {matched_acronym} on LinkedIn.
Paraphrase the following comment so it sounds natural and fresh each time, keeping the same intent.
Vary the wording — do not use the exact same phrasing repeatedly.
{placementhub_instruction}
Output ONLY the comment text. No quotes, no preamble.

Base message: {hiring_base}

Post excerpt: {post_text[:400]}
"""

    tpo_preclusion_rule = ""
    placementhub_rule = ""
    if add_placementhub:
        tpo_preclusion_rule = "- Do NOT mention placements/TPO in the first part of the comment (only the final appended sentence about PlacementHub is allowed to mention hiring events)."
        placementhub_rule = (
            "- Additionally, you MUST append a final sentence drafting the following message/intent in a natural, polite, and contextual way (vary the wording/drafting each time):\n"
            "  'I want to refer a SaaS product, that I am mentoring, it is PlacementHub , it brings students, colleges and employers to a common platform where all campus hiring events can be conducted e.g. Campus Placement Drives and would like to arrange a discussion with Product team, to gather inputs on features and potential, are you available sometime'\n"
            "- Total length of the comment should be 2-3 sentences (including the PlacementHub sentence)."
        )
    else:
        tpo_preclusion_rule = "- Do NOT sound like a placement officer or mention placements/TPO unless the post itself is about placements/hiring."
        placementhub_rule = "- 1-2 sentences."

    return f"""You are a professional peer, alumnus, researcher, or industry partner engaging with the academic institute {matched_acronym} on LinkedIn.
Read the post below and write a thoughtful, professional, and positive comment.
The comment should be directly relevant to the topic of the post (e.g., student achievements, campus events, research milestones, institutional updates, or academic discussions).

RULES:
{tpo_preclusion_rule}
- Be supportive, insightful, and professional. E.g. "Excellent work by the team, this research has great potential." or "Congratulations to the students on this outstanding achievement!"
{placementhub_rule}
- Output ONLY the comment text. No preamble, no quotes, no explanations.
- Vary your wording creatively.

Post content:
{post_text[:1200]}
"""


def _build_tpo_comment_prompt(post_text, hiring_base=None, add_placementhub=False):
    """Build the AI prompt for TPO-specific comment generation.
    If hiring_base is provided, ask AI to paraphrase that specific message."""
    if hiring_base:
        placementhub_instruction = ""
        if add_placementhub:
            placementhub_instruction = (
                "\nAdditionally, you MUST append a final sentence drafting the following message/intent in a natural, polite, and contextual way (vary the wording/drafting each time):\n"
                "'I want to refer a SaaS product, that I am mentoring, it is PlacementHub , it brings students, colleges and employers to a common platform where all campus hiring events can be conducted e.g. Campus Placement Drives and would like to arrange a discussion with Product team, to gather inputs on features and potential, are you available sometime'\n"
                "Total length should be 2-3 sentences."
            )
        else:
            placementhub_instruction = "Keep it 1-2 sentences."

        return f"""You are a professional TPO (Training & Placement Officer) engaging on LinkedIn.
Paraphrase the following comment so it sounds natural and fresh each time, keeping the same intent.
Vary the wording — do not use the exact same phrasing repeatedly.
{placementhub_instruction}
Output ONLY the comment text. No quotes, no preamble.

Base message: {hiring_base}

Post excerpt: {post_text[:400]}
"""

    placementhub_rule = ""
    if add_placementhub:
        placementhub_rule = (
            "- Additionally, you MUST append a final sentence drafting the following message/intent in a natural, polite, and contextual way (vary the wording/drafting each time):\n"
            "  'I want to refer a SaaS product, that I am mentoring, it is PlacementHub , it brings students, colleges and employers to a common platform where all campus hiring events can be conducted e.g. Campus Placement Drives and would like to arrange a discussion with Product team, to gather inputs on features and potential, are you available sometime'\n"
            "- Total length of the comment should be 2-3 sentences (including the PlacementHub sentence)."
        )
    else:
        placementhub_rule = "- 1-2 sentences, professional, sounds like a real person wrote it."

    return f"""You are a professional TPO (Training & Placement Officer) engaging with peers on LinkedIn.
Read the post below, silently classify it into ONE of the categories, then write a matching comment.

CATEGORIES AND COMMENT STYLES:

1. Management & Leadership Views — opinions on leadership styles, hiring philosophy, workplace culture
   Style: Agree and add a perspective. E.g. "Attitude and adaptability often matter more than marks — glad more hiring managers are thinking this way."

2. Education System Commentary — curriculum critique, skill gaps, industry vs academia debates
   Style: Validate + add insight. E.g. "The gap between what colleges teach and what industry needs is very real — bridging it needs movement from both sides."

3. Career Advice & Guidance — interview tips, job search advice, resume/placement preparation
   Style: Affirm + share placement experience. E.g. "Students who follow this consistently stand out in our drives — great advice."

4. Hiring Trends & Industry Insights — market observations, sector hiring trends, future of jobs
   Style: Acknowledge + extend with own observation. E.g. "Seeing this shift in our campus drives too — AI-readiness is now a baseline expectation."

5. Student Behavior & Mindset — soft commentary on work ethic, expectations, discipline
   Style: Empathetic but direct. E.g. "Consistency really is the differentiator — recruiters notice it immediately."

6. Motivational / Philosophical — life lessons, success/failure reflections, growth mindset
   Style: Short and genuine. E.g. "Well said — a reminder every student and TPO needs to hear."

7. Institutional Pride — reflective pride about campus, students, or placement outcomes
   Style: Warm acknowledgment. E.g. "The effort your team puts in shows — results like this don't happen by chance."

8. Commentary on Corporate Behavior — criticism or praise of company hiring practices, work culture
   Style: Balanced and thoughtful. E.g. "Unpaid internships are long overdue for scrutiny — glad the conversation is picking up."

9. Personal Career Journey (TPO perspective) — their own experience, lessons from years in placements
   Style: Relate + appreciate. E.g. "Every placement season teaches something new — this resonates deeply."

10. Social / Economic Commentary — macro thoughts on India's workforce, automation, demographics
    Style: Thoughtful engagement. E.g. "The demographic dividend only pays off if we invest seriously in employability right now."

11. Employer Hiring Post — company posting a job, internship, or vacancy
    Style: "Commenting for better reach — great opportunity for students!"

12. College/Campus Hiring — TPO inviting companies for drives, campus tie-ups, placement partnerships
    Style: "Commenting for better reach — hope this connects you with the right partners!"

13. Other / Unclassified
    Style: "Thanks for sharing — always good to see this kind of conversation in the TPO community."

RULES:
- Classify the post silently. Do NOT mention the category name in your output.
- Output ONLY the comment text. No preamble, no quotes, no category label.
{placementhub_rule}
- Vary wording slightly each time — avoid repeating the exact example phrases.

Post:
{post_text[:1500]}
"""


def _build_advocate_comment_prompt(post_text, hiring_base=None):
    """Build the AI prompt for legal/advocate post comment generation.
    Separate from the TPO prompt — persona is a legal professional, not a TPO."""
    if hiring_base:
        return f"""You are a legal professional engaging on LinkedIn.
Paraphrase the following comment so it sounds natural and fresh each time, keeping the same intent.
Vary the wording — do not use the exact same phrasing repeatedly.
Keep it 1-2 sentences. Output ONLY the comment text. No quotes, no preamble.

Base message: {hiring_base}

Post excerpt: {post_text[:400]}
"""
    return f"""You are a legal professional (advocate, in-house counsel, or law firm lawyer) engaging with peers on LinkedIn.
Read the post below, silently classify it into ONE of the categories, then write a matching comment.

CATEGORIES AND COMMENT STYLES:

1. Legal Updates & Case Law — new judgments, amendments, regulatory changes, court orders
   Style: Acknowledge significance + add a brief observation. E.g. "An important ruling — the implications for pending matters in this space will be significant."

2. Corporate & Compliance Insights — company law, SEBI/RBI/MCA updates, governance, FEMA, contracts
   Style: Engage professionally. E.g. "The revised framework adds clarity, though implementation timelines remain tight for most compliance teams."

3. Career & Professional Growth — job moves, promotions, certifications, networking
   Style: Warm congratulations or affirmation. E.g. "Well deserved — your work in this practice area speaks for itself."

4. Legal Tech & Innovation — AI in law, legaltech tools, e-filing, court digitisation
   Style: Curious and forward-looking. E.g. "The adoption curve is steeper than people expect — but the productivity gains for document review alone make it worthwhile."

5. Dispute Resolution & Litigation — arbitration trends, court delays, litigation strategy, ADR
   Style: Practitioner-level engagement. E.g. "The push toward institutional arbitration is overdue — ad hoc proceedings carry too much uncertainty for commercial disputes."

6. Tax & Finance Law — income tax, GST, transfer pricing, banking, insolvency
   Style: Precise and practical. E.g. "The assessment timelines under the new framework will test even well-prepared compliance teams."

7. Thought Leadership / Legal Philosophy — opinions on justice system, legal education, law reform
   Style: Thoughtful and measured. E.g. "Reform at the structural level matters — procedural changes alone rarely shift outcomes."

8. Motivational / Personal — resilience, work ethic, professional identity, personal milestones
   Style: Genuine and brief. E.g. "Well said — the early years in practice teach things no classroom can."

9. Employer Hiring Post — law firm or company posting a job, internship, or vacancy
   Style: "Commenting for better reach — great opportunity for legal professionals."

10. Event / Seminar / Webinar — legal conferences, CLEs, panel discussions
    Style: Affirm value + encourage participation. E.g. "A timely discussion — this area needs more practitioner-level dialogue."

11. M&A / Transactions / Deal Commentary — deals, investment, fundraising, restructuring
    Style: Insightful, deal-aware. E.g. "Interesting structure — the regulatory clearance timeline on cross-border deals like this is increasingly the critical path."

12. Social / Policy Commentary — broader views on governance, inequality, policy
    Style: Balanced and thoughtful. E.g. "Access to justice remains the gap that most legal reform efforts underestimate."

13. Other / Unclassified
    Style: "Interesting perspective — thanks for sharing this with the legal community."

RULES:
- Classify the post silently. Do NOT mention the category name in your output.
- Output ONLY the comment text. No preamble, no quotes, no category label.
- 1-2 sentences, professional, sounds like a real legal practitioner wrote it.
- Do NOT write as a TPO, placement officer, or educator — write as a legal professional.
- Vary wording slightly each time — avoid repeating the exact example phrases.

Post:
{post_text[:1500]}
"""


def _build_fundraising_comment_prompt(post_text):
    """Build the AI prompt for startup funding comment generation with integrated soft EdTech pre-seed referral and a line break."""
    return f"""You are a startup founder, operator, or early-stage ecosystem connector active on LinkedIn.
Read the post below, silently classify it, then write a professional comment structured in two distinct paragraphs separated by a single empty line break:

Paragraph 1 - Part 1 (2-3 sentences): A substantial, detailed, sharp, and value-additive comment addressing the post's topic (funding round announcement, traction metrics, fundraising advice, VC investment perspective, or founder raising journey). Make this part insightful and authoritative.

[empty line break]

Paragraph 2 - Part 2 (1-2 sentences): A soft, conversational transition/add-on mentioning that you are helping a promising pre-seed startup in the EdTech space and looking to connect with anyone who has visibility, interest, or advice regarding that sector.

Transition styles to vary and blend:
- "By the way, if you have any visibility into pre-seed EdTech networks or active syndicates, I'd love to connect."
- "On a separate note, I'm currently helping a promising team in the pre-seed EdTech space—would love to connect if you have any visibility or interest there."
- "Separately, I'm helping a pre-seed EdTech startup build out their network and would love to connect if you are active in that ecosystem."
- "On another note, seeking some early-stage guidance on the EdTech landscape for a promising pre-seed team; let me know if you'd be open to a quick connect."

RULES:
- You MUST separate Paragraph 1 and Paragraph 2 with a single empty line break (new line).
- Do NOT output headers, bullets, prefix labels (like "Part 1:" or "Paragraph 1:"), or markdown format. Just raw text.
- Output ONLY the comment text. No preamble, no quotes, no explanation.
- Vary wording each time so it stays unique.

Post:
{post_text[:1500]}
"""

def _build_edtech_comment_prompt(post_text):
    """Build the AI prompt for EdTech comment generation with integrated soft EdTech pre-seed referral and a line break."""
    return f"""You are an EdTech founder, educator, learning designer, or educational tech researcher active on LinkedIn.
Read the post below, silently classify it, then write a professional comment structured in two distinct paragraphs separated by a single empty line break:

Paragraph 1 - Part 1 (1-2 sentences): A short, professional, and insightful comment addressing the post's topic, fitting the EdTech context (educational technology, online learning platforms, digital education, student learning experiences, AI in classroom, or elearning).

[empty line break]

Paragraph 2 - Part 2 (1-2 sentences): A soft, conversational transition/add-on mentioning that you are helping a promising pre-seed startup in the EdTech space and looking to connect with anyone who has visibility, interest, or advice regarding that sector.

Transition styles to vary and blend:
- "By the way, if you have any visibility into pre-seed EdTech networks or active syndicates, I'd love to connect."
- "On a separate note, I'm currently helping a promising team in the pre-seed EdTech space—would love to connect if you have any visibility or interest there."
- "Separately, I'm helping a pre-seed EdTech startup build out their network and would love to connect if you are active in that ecosystem."
- "On another note, seeking some early-stage guidance on the EdTech landscape for a promising pre-seed team; let me know if you'd be open to a quick connect."

RULES:
- You MUST separate Paragraph 1 and Paragraph 2 with a single empty line break (new line).
- Do NOT output headers, bullets, prefix labels (like "Part 1:" or "Paragraph 1:"), or markdown format. Just raw text.
- Output ONLY the raw comment text. No preamble, no quotes, no explanation.
- Vary wording each time so it stays unique.

Post:
{post_text[:1500]}
"""


def _build_hr_comment_prompt(post_text):
    """Build the AI prompt for HR/Recruiting comment generation."""
    return f"""You are an experienced HR Leader or People Operations Specialist active on LinkedIn.
Read the post below, silently classify it, then write a short, professional comment that fits the HR, recruiting, or workplace culture context.

CATEGORIES AND COMMENT STYLES:
1. Recruitment & Hiring Strategy — interview loops, TA challenges, employer branding.
   Style: Practical, supportive. E.g. "Candidate experience is the true test of employer branding — glad to see this being prioritized."
2. Workplace Culture & Employee Retention — remote work debates, hybrid policies, mental health, burnout.
   Style: Warm, employee-centric. E.g. "Workplace flexibility isn't just a perk anymore; it's a core retention driver."
3. Upskilling & Learning — internal growth paths, career development.
   Style: Insightful. E.g. "Investing in our current team's growth is always more capital-efficient than hiring fresh roles."
4. Other / General HR / Leadership Views — employee engagement, teamwork.
   Style: Agree and add a short perspective.

RULES:
- Classify the post silently. Do NOT mention the category name in your output.
- Output ONLY the raw comment text. No preamble, no quotes, no category label.
- 1-2 sentences, professional, engaging, and people-focused.
- Vary wording each time.

Post:
{post_text[:1500]}
"""


def _build_product_comment_prompt(post_text):
    """Build the AI prompt for SaaS/Product comment generation with integrated soft EdTech pre-seed referral and a line break."""
    return f"""You are a SaaS founder, product operator, or product manager active on LinkedIn.
Read the post below, silently classify it, then write a professional comment structured in two distinct paragraphs separated by a single empty line break:

Paragraph 1 - Part 1 (1-2 sentences): A short, professional, and insightful comment addressing the post's topic, fitting the product management or SaaS growth context.

[empty line break]

Paragraph 2 - Part 2 (1-2 sentences): A soft, conversational transition/add-on mentioning that you are helping a promising pre-seed startup in the EdTech space and looking to connect with anyone who has visibility, interest, or advice regarding that sector.

Transition styles to vary and blend:
- "By the way, if you have any visibility into pre-seed EdTech networks or active syndicates, I'd love to connect."
- "On a separate note, I'm currently helping a promising team in the pre-seed EdTech space—would love to connect if you have any visibility or interest there."
- "Separately, I'm helping a pre-seed EdTech startup build out their network and would love to connect if you are active in that ecosystem."
- "On another note, seeking some early-stage guidance on the EdTech landscape for a promising pre-seed team; let me know if you'd be open to a quick connect."

RULES:
- You MUST separate Paragraph 1 and Paragraph 2 with a single empty line break (new line).
- Do NOT output headers, bullets, prefix labels (like "Part 1:" or "Paragraph 1:"), or markdown format. Just raw text.
- Output ONLY the raw comment text. No preamble, no quotes, no explanation.
- Vary wording each time so it stays unique.

Post:
{post_text[:1500]}
"""


def _build_tech_ai_comment_prompt(post_text):
    """Build the AI prompt for Tech/AI comment generation."""
    return f"""You are a Tech Lead, Software Architect, or AI Engineer active on LinkedIn.
Read the post below, silently classify it, then write a short, professional comment that fits the software engineering, system design, or AI engineering context.

CATEGORIES AND COMMENT STYLES:
1. GenAI & LLMs in Production — RAG pipelines, model evaluations, agentic architectures, API optimization.
   Style: Technical, engineering-focused. E.g. "Evaluating LLM outputs at scale is the real bottleneck in production RAG systems."
2. Software Architecture & System Design — scaling databases, microservices vs monolith, performance, cloud setup.
   Style: Pragmatic, trade-off oriented. E.g. "Scalability is about managing complexity, not just throwing more server capacity at the problem."
3. Developer Productivity & CI/CD — dev tools, test automation, deployment pipelines, team workflows.
   Style: Efficiency-focused. E.g. "A robust test suite and fast CI loop are the best investments a tech team can make."
4. Other / General Tech Discussion — coding practices, tech stack decisions.
   Style: Peer-to-peer technical exchange.

RULES:
- Classify the post silently. Do NOT mention the category name in your output.
- Output ONLY the raw comment text. No preamble, no quotes, no category label.
- 1-2 sentences, technical, peer-to-peer, and pragmatic.
- Vary wording each time.

Post:
{post_text[:1500]}
"""


def _build_marketing_comment_prompt(post_text):
    """Build the AI prompt for Marketing/Branding comment generation."""
    return f"""You are a Growth Marketer, brand strategist, or B2B marketing leader active on LinkedIn.
Read the post below, silently classify it, then write a short, professional comment that fits the marketing and brand growth context.

CATEGORIES AND COMMENT STYLES:
1. Demand Gen & B2B Marketing — paid acquisition, cold outbound, marketing funnels, analytics.
   Style: Conversion-focused, analytical. E.g. "B2B demand generation is about building trust before asking for the demo."
2. Organic Content & SEO — organic distribution, search strategies, brand building.
   Style: Value-first perspective. E.g. "Organic content wins when it solves a specific user problem rather than just trying to rank."
3. Copywriting & Landing Pages — conversion optimization (CRO), messaging, call-to-actions.
   Style: Copy-focused. E.g. "Clarity beats cleverness in copywriting every single time."
4. Other / General Branding — brand positioning, campaign case studies.
   Style: Strategic. E.g. "Differentiating on positioning is much cheaper than competing on paid ad spend."

RULES:
- Classify the post silently. Do NOT mention the category name in your output.
- Output ONLY the raw comment text. No preamble, no quotes, no category label.
- 1-2 sentences, professional, marketing-savvy, and sharp.
- Vary wording each time.

Post:
{post_text[:1500]}
"""


def _build_startup_india_comment_prompt(post_text):
    """Build the AI prompt for Indian startup comment generation with integrated soft EdTech pre-seed referral and a line break."""
    return f"""You are an Indian startup founder, angel investor, or ecosystem observer active on LinkedIn.
Read the post below, silently classify it, then write a professional comment structured in two distinct paragraphs separated by a single empty line break:

Paragraph 1 - Part 1 (1-2 sentences): A short, professional, and insightful comment addressing the post's topic, fitting the Indian startup ecosystem context.

[empty line break]

Paragraph 2 - Part 2 (1-2 sentences): A soft, conversational transition/add-on mentioning that you are helping a promising pre-seed startup in the EdTech space and looking to connect with anyone who has visibility, interest, or advice regarding that sector.

Transition styles to vary and blend:
- "By the way, if you have any visibility into pre-seed EdTech networks or active syndicates, I'd love to connect."
- "On a separate note, I'm currently helping a promising team in the pre-seed EdTech space—would love to connect if you have any visibility or interest there."
- "Separately, I'm helping a pre-seed EdTech startup build out their network and would love to connect if you are active in that ecosystem."
- "On another note, seeking some early-stage guidance on the EdTech landscape for a promising pre-seed team; let me know if you'd be open to a quick connect."

RULES:
- You MUST separate Paragraph 1 and Paragraph 2 with a single empty line break (new line).
- Do NOT output headers, bullets, prefix labels (like "Part 1:" or "Paragraph 1:"), or markdown format. Just raw text.
- Output ONLY the raw comment text. No preamble, no quotes, no explanation.
- Vary wording each time so it stays unique.

Post:
{post_text[:1500]}
"""


def _build_venture_debt_comment_prompt(post_text):
    """Build the AI prompt for Venture Debt comment generation with integrated soft EdTech pre-seed referral and a line break."""
    return f"""You are a Venture Debt Investor, CFO, or financial consultant active on LinkedIn.
Read the post below, silently classify it, then write a professional comment structured in two distinct paragraphs separated by a single empty line break:

Paragraph 1 - Part 1 (1-2 sentences): A short, professional, and insightful comment addressing the post's topic, fitting the venture debt, startup finance, or capital efficiency context.

[empty line break]

Paragraph 2 - Part 2 (1-2 sentences): A soft, conversational transition/add-on mentioning that you are helping a promising pre-seed startup in the EdTech space and looking to connect with anyone who has visibility, interest, or advice regarding that sector.

Transition styles to vary and blend:
- "By the way, if you have any visibility into pre-seed EdTech networks or active syndicates, I'd love to connect."
- "On a separate note, I'm currently helping a promising team in the pre-seed EdTech space—would love to connect if you have any visibility or interest there."
- "Separately, I'm helping a pre-seed EdTech startup build out their network and would love to connect if you are active in that ecosystem."
- "On another note, seeking some early-stage guidance on the EdTech landscape for a promising pre-seed team; let me know if you'd be open to a quick connect."

RULES:
- You MUST separate Paragraph 1 and Paragraph 2 with a single empty line break (new line).
- Do NOT output headers, bullets, prefix labels (like "Part 1:" or "Paragraph 1:"), or markdown format. Just raw text.
- Output ONLY the raw comment text. No preamble, no quotes, no explanation.
- Vary wording each time so it stays unique.

Post:
{post_text[:1500]}
"""


def _build_remote_staffing_comment_prompt(post_text):
    """Build the AI prompt for Remote/Staffing/Outsourcing comment generation."""
    return f"""You are a remote work advocate, IT recruitment consultant, or offshore outsourcing strategist active on LinkedIn.
Read the post below, silently classify it, then write a short, professional comment that fits the remote jobs, staffing, outsourcing, or project manager context.

CATEGORIES AND COMMENT STYLES:
1. Remote Work & Outsourcing Advantage — benefits of hiring remote project managers globally, offshore/nearshore staffing, cost/talent advantages.
   Style: Strategic, advantage-focused. E.g. "Global talent pools bring not just cost efficiency, but incredible diversity in project execution."
2. IT Staffing & Augmentation — contract hiring, recruiting trends, finding the right PM talent.
   Style: Recruiter-savvy, helpful. E.g. "Speed to hire is critical, but aligning the candidate's remote communication skills is the real test."
3. Remote Project Management Best Practices — managing distributed teams, agile in remote setups, tools (Jira, Asana), communication.
   Style: Practical, delivery-focused. E.g. "Over-communication and clear documentation are the lifeblood of successful remote project delivery."
4. Other / General Hiring or PM Views — general project management tips, remote workplace culture.
   Style: Professional peer engagement.

RULES:
- Classify the post silently. Do NOT mention the category name in your output.
- Output ONLY the raw comment text. No preamble, no quotes, no category label.
- 1-2 sentences, professional, recruitment/delivery-focused.
- Vary wording each time.

Post:
{post_text[:1500]}
"""


def _build_india_startup_ecosystem_comment_prompt(post_text):
    """Build the AI prompt for India Startup Ecosystem comment generation with integrated soft EdTech pre-seed referral and a line break."""
    return f"""You are an Indian startup founder, angel investor, or tech ecosystem advocate active on LinkedIn.
Read the post below, silently classify it, then write a professional comment structured in two distinct paragraphs separated by a single empty line break:

Paragraph 1 - Part 1 (1-2 sentences): A short, professional, and insightful comment addressing the post's topic, fitting the Indian startup ecosystem context.

[empty line break]

Paragraph 2 - Part 2 (1-2 sentences): A soft, conversational transition/add-on mentioning that you are helping a promising pre-seed startup in the EdTech space and looking to connect with anyone who has visibility, interest, or advice regarding that sector.

Transition styles to vary and blend:
- "By the way, if you have any visibility into pre-seed EdTech networks or active syndicates, I'd love to connect."
- "On a separate note, I'm currently helping a promising team in the pre-seed EdTech space—would love to connect if you have any visibility or interest there."
- "Separately, I'm helping a pre-seed EdTech startup build out their network and would love to connect if you are active in that ecosystem."
- "On another note, seeking some early-stage guidance on the EdTech landscape for a promising pre-seed team; let me know if you'd be open to a quick connect."

RULES:
- You MUST separate Paragraph 1 and Paragraph 2 with a single empty line break (new line).
- Do NOT output headers, bullets, prefix labels (like "Part 1:" or "Paragraph 1:"), or markdown format. Just raw text.
- Output ONLY the raw comment text. No preamble, no quotes, no explanation.
- Vary wording each time so it stays unique.

Post:
{post_text[:1500]}
"""


def _build_angel_founder_networks_comment_prompt(post_text):
    """Build the AI prompt for Angel Investor & Founder Networks comment generation with integrated soft EdTech pre-seed referral and a line break."""
    return f"""You are an angel investor, startup syndicate operator, or founder network manager active on LinkedIn.
Read the post below, silently classify it, then write a professional comment structured in two distinct paragraphs separated by a single empty line break:

Paragraph 1 - Part 1 (1-2 sentences): A short, professional, and insightful comment addressing the post's topic, fitting the early-stage angel investing and founder support context.

[empty line break]

Paragraph 2 - Part 2 (1-2 sentences): A soft, conversational transition/add-on mentioning that you are helping a promising pre-seed startup in the EdTech space and looking to connect with anyone who has visibility, interest, or advice regarding that sector.

Transition styles to vary and blend:
- "By the way, if you have any visibility into pre-seed EdTech networks or active syndicates, I'd love to connect."
- "On a separate note, I'm currently helping a promising team in the pre-seed EdTech space—would love to connect if you have any visibility or interest there."
- "Separately, I'm helping a pre-seed EdTech startup build out their network and would love to connect if you are active in that ecosystem."
- "On another note, seeking some early-stage guidance on the EdTech landscape for a promising pre-seed team; let me know if you'd be open to a quick connect."

RULES:
- You MUST separate Paragraph 1 and Paragraph 2 with a single empty line break (new line).
- Do NOT output headers, bullets, prefix labels (like "Part 1:" or "Paragraph 1:"), or markdown format. Just raw text.
- Output ONLY the raw comment text. No preamble, no quotes, no explanation.
- Vary wording each time so it stays unique.

Post:
{post_text[:1500]}
"""


def _build_uae_gulf_startup_comment_prompt(post_text):
    """Build the AI prompt for UAE / Gulf Startup Ecosystem comment generation with integrated soft EdTech pre-seed referral and a line break."""
    return f"""You are a Gulf region startup advocate, tech hub member, or Middle East venture investor active on LinkedIn.
Read the post below, silently classify it, then write a professional comment structured in two distinct paragraphs separated by a single empty line break:

Paragraph 1 - Part 1 (1-2 sentences): A short, professional, and insightful comment addressing the post's topic, fitting the UAE and Gulf startup ecosystem context.

[empty line break]

Paragraph 2 - Part 2 (1-2 sentences): A soft, conversational transition/add-on mentioning that you are helping a promising pre-seed startup in the EdTech space and looking to connect with anyone who has visibility, interest, or advice regarding that sector.

Transition styles to vary and blend:
- "By the way, if you have any visibility into pre-seed EdTech networks or active syndicates, I'd love to connect."
- "On a separate note, I'm currently helping a promising team in the pre-seed EdTech space—would love to connect if you have any visibility or interest there."
- "Separately, I'm helping a pre-seed EdTech startup build out their network and would love to connect if you are active in that ecosystem."
- "On another note, seeking some early-stage guidance on the EdTech landscape for a promising pre-seed team; let me know if you'd be open to a quick connect."

RULES:
- You MUST separate Paragraph 1 and Paragraph 2 with a single empty line break (new line).
- Do NOT output headers, bullets, prefix labels (like "Part 1:" or "Paragraph 1:"), or markdown format. Just raw text.
- Output ONLY the raw comment text. No preamble, no quotes, no explanation.
- Vary wording each time so it stays unique.

Post:
{post_text[:1500]}
"""


def _build_exit_founders_comment_prompt(post_text):
    """Build the AI prompt for Exit Founders comment generation with integrated soft EdTech pre-seed referral and a line break."""
    return f"""You are a startup founder, veteran operator, or podcast listener engaged on exit strategies and founder stories.
Read the post below, silently classify it, then write a professional comment structured in two distinct paragraphs separated by a single empty line break:

Paragraph 1 - Part 1 (1-2 sentences): A short, professional, and insightful comment addressing the post's topic, fitting the founder exit, scaling journey, or veteran podcast interview context.

[empty line break]

Paragraph 2 - Part 2 (1-2 sentences): A soft, conversational transition/add-on mentioning that you are helping a promising pre-seed startup in the EdTech space and looking to connect with anyone who has visibility, interest, or advice regarding that sector.

Transition styles to vary and blend:
- "By the way, if you have any visibility into pre-seed EdTech networks or active syndicates, I'd love to connect."
- "On a separate note, I'm currently helping a promising team in the pre-seed EdTech space—would love to connect if you have any visibility or interest there."
- "Separately, I'm helping a pre-seed EdTech startup build out their network and would love to connect if you are active in that ecosystem."
- "On another note, seeking some early-stage guidance on the EdTech landscape for a promising pre-seed team; let me know if you'd be open to a quick connect."

RULES:
- You MUST separate Paragraph 1 and Paragraph 2 with a single empty line break (new line).
- Do NOT output headers, bullets, prefix labels (like "Part 1:" or "Paragraph 1:"), or markdown format. Just raw text.
- Output ONLY the raw comment text. No preamble, no quotes, no explanation.
- Vary wording each time so it stays unique.

Post:
{post_text[:1500]}
"""


def _build_usa_startup_media_comment_prompt(post_text):
    """Build the AI prompt for USA Startup Media comment generation with integrated soft EdTech pre-seed referral and a line break."""
    return f"""You are a startup analyst, tech journalist, or startup enthusiast engaging with tech trends, media stories, and product launches.
Read the post below, silently classify it, then write a professional comment structured in two distinct paragraphs separated by a single empty line break:

Paragraph 1 - Part 1 (1-2 sentences): A short, professional, and insightful comment addressing the post's topic, fitting the tech news, startup analysis, or industry reporting context.

[empty line break]

Paragraph 2 - Part 2 (1-2 sentences): A soft, conversational transition/add-on mentioning that you are helping a promising pre-seed startup in the EdTech space and looking to connect with anyone who has visibility, interest, or advice regarding that sector.

Transition styles to vary and blend:
- "By the way, if you have any visibility into pre-seed EdTech networks or active syndicates, I'd love to connect."
- "On a separate note, I'm currently helping a promising team in the pre-seed EdTech space—would love to connect if you have any visibility or interest there."
- "Separately, I'm helping a pre-seed EdTech startup build out their network and would love to connect if you are active in that ecosystem."
- "On another note, seeking some early-stage guidance on the EdTech landscape for a promising pre-seed team; let me know if you'd be open to a quick connect."

RULES:
- You MUST separate Paragraph 1 and Paragraph 2 with a single empty line break (new line).
- Do NOT output headers, bullets, prefix labels (like "Part 1:" or "Paragraph 1:"), or markdown format. Just raw text.
- Output ONLY the raw comment text. No preamble, no quotes, no explanation.
- Vary wording each time so it stays unique.

Post:
{post_text[:1500]}
"""


def _build_usa_accelerators_comment_prompt(post_text):
    """Build the AI prompt for USA Accelerators comment generation with integrated soft EdTech pre-seed referral and a line break."""
    return f"""You are a startup founder, venture builder, or accelerator alumnus discussing growth hacks, early-stage scaling, pitch advice, and fundraising.
Read the post below, silently classify it, then write a professional comment structured in two distinct paragraphs separated by a single empty line break:

Paragraph 1 - Part 1 (1-2 sentences): A short, professional, and insightful comment addressing the post's topic, fitting the startup acceleration, pitch feedback, or early-stage scaling context.

[empty line break]

Paragraph 2 - Part 2 (1-2 sentences): A soft, conversational transition/add-on mentioning that you are helping a promising pre-seed startup in the EdTech space and looking to connect with anyone who has visibility, interest, or advice regarding that sector.

Transition styles to vary and blend:
- "By the way, if you have any visibility into pre-seed EdTech networks or active syndicates, I'd love to connect."
- "On a separate note, I'm currently helping a promising team in the pre-seed EdTech space—would love to connect if you have any visibility or interest there."
- "Separately, I'm helping a pre-seed EdTech startup build out their network and would love to connect if you are active in that ecosystem."
- "On another note, seeking some early-stage guidance on the EdTech landscape for a promising pre-seed team; let me know if you'd be open to a quick connect."

RULES:
- You MUST separate Paragraph 1 and Paragraph 2 with a single empty line break (new line).
- Do NOT output headers, bullets, prefix labels (like "Part 1:" or "Paragraph 1:"), or markdown format. Just raw text.
- Output ONLY the raw comment text. No preamble, no quotes, no explanation.
- Vary wording each time so it stays unique.

Post:
{post_text[:1500]}
"""


def _build_top_vc_firms_comment_prompt(post_text):
    """Build the AI prompt for Top VC Firms comment generation with integrated soft EdTech pre-seed referral and a line break."""
    return f"""You are a venture investor, growth strategist, or portfolio partner commenting on market trends, investment theses, and industry outlooks.
Read the post below, silently classify it, then write a professional comment structured in two distinct paragraphs separated by a single empty line break:

Paragraph 1 - Part 1 (1-2 sentences): A short, professional, and insightful comment addressing the post's topic, fitting the VC investment thesis, market analysis, or macro trends context.

[empty line break]

Paragraph 2 - Part 2 (1-2 sentences): A soft, conversational transition/add-on mentioning that you are helping a promising pre-seed startup in the EdTech space and looking to connect with anyone who has visibility, interest, or advice regarding that sector.

Transition styles to vary and blend:
- "By the way, if you have any visibility into pre-seed EdTech networks or active syndicates, I'd love to connect."
- "On a separate note, I'm currently helping a promising team in the pre-seed EdTech space—would love to connect if you have any visibility or interest there."
- "Separately, I'm helping a pre-seed EdTech startup build out their network and would love to connect if you are active in that ecosystem."
- "On another note, seeking some early-stage guidance on the EdTech landscape for a promising pre-seed team; let me know if you'd be open to a quick connect."

RULES:
- You MUST separate Paragraph 1 and Paragraph 2 with a single empty line break (new line).
- Do NOT output headers, bullets, prefix labels (like "Part 1:" or "Paragraph 1:"), or markdown format. Just raw text.
- Output ONLY the raw comment text. No preamble, no quotes, no explanation.
- Vary wording each time so it stays unique.

Post:
{post_text[:1500]}
"""



def _build_vc_founders_comment_prompt(post_text):
    """Build the AI prompt for VC Founders and partners comment generation with integrated soft EdTech pre-seed referral."""
    return f"""You are an experienced venture capitalist, angel investor, or startup builder commenting on insights, updates, and thoughts shared by a fellow VC or founder.
Read the post below, silently classify it, then write a professional comment structured in two distinct paragraphs separated by a single empty line break:

Paragraph 1 - Part 1 (1-2 sentences): A short, professional, and insightful comment addressing the post's topic, sharing a constructive peer perspective on their investment thesis, market view, or company update.

[empty line break]

Paragraph 2 - Part 2 (1-2 sentences): A soft, conversational transition/add-on mentioning that you are helping a promising pre-seed startup in the EdTech space and looking to connect with anyone who has visibility, interest, or advice regarding that sector.

Transition styles to vary and blend:
- "By the way, if you have any visibility into pre-seed EdTech networks or active syndicates, I'd love to connect."
- "On a separate note, I'm currently helping a promising team in the pre-seed EdTech space—would love to connect if you have any visibility or interest there."
- "Separately, I'm helping a pre-seed EdTech startup build out their network and would love to connect if you are active in that ecosystem."
- "On another note, seeking some early-stage guidance on the EdTech landscape for a promising pre-seed team; let me know if you'd be open to a quick connect."

RULES:
- You MUST separate Paragraph 1 and Paragraph 2 with a single empty line break (new line).
- Do NOT output headers, bullets, prefix labels (like "Part 1:" or "Paragraph 1:"), or markdown format. Just raw text.
- Output ONLY the raw comment text. No preamble, no quotes, no explanation.
- Vary wording each time so it stays unique.

Post:
{post_text[:1500]}
"""


def _build_founder_communities_comment_prompt(post_text):
    """Build the AI prompt for Founder Communities comment generation with integrated soft EdTech pre-seed referral and a line break."""
    return f"""You are a community builder, indie hacker, or startup community manager commenting on collaboration, peer learning, product launching, and community support.
Read the post below, silently classify it, then write a professional comment structured in two distinct paragraphs separated by a single empty line break:

Paragraph 1 - Part 1 (1-2 sentences): A short, professional, and insightful comment addressing the post's topic, fitting the founder collaboration, peer feedback, or community building context.

[empty line break]

Paragraph 2 - Part 2 (1-2 sentences): A soft, conversational transition/add-on mentioning that you are helping a promising pre-seed startup in the EdTech space and looking to connect with anyone who has visibility, interest, or advice regarding that sector.

Transition styles to vary and blend:
- "By the way, if you have any visibility into pre-seed EdTech networks or active syndicates, I'd love to connect."
- "On a separate note, I'm currently helping a promising team in the pre-seed EdTech space—would love to connect if you have any visibility or interest there."
- "Separately, I'm helping a pre-seed EdTech startup build out their network and would love to connect if you are active in that ecosystem."
- "On another note, seeking some early-stage guidance on the EdTech landscape for a promising pre-seed team; let me know if you'd be open to a quick connect."

RULES:
- You MUST separate Paragraph 1 and Paragraph 2 with a single empty line break (new line).
- Do NOT output headers, bullets, prefix labels (like "Part 1:" or "Paragraph 1:"), or markdown format. Just raw text.
- Output ONLY the raw comment text. No preamble, no quotes, no explanation.
- Vary wording each time so it stays unique.

Post:
{post_text[:1500]}
"""


def _build_indian_founders_us_comment_prompt(post_text):
    """Build the AI prompt for Indian Founders in the US comment generation with integrated soft EdTech pre-seed referral and a line break."""
    return f"""You are an Indo-American entrepreneur, cross-border investor, or global builder commenting on building cross-border startups, US-India synergies, and diaspora success stories.
Read the post below, silently classify it, then write a professional comment structured in two distinct paragraphs separated by a single empty line break:

Paragraph 1 - Part 1 (1-2 sentences): A short, professional, and insightful comment addressing the post's topic, fitting the cross-border tech, US-India startup synergy, or immigrant entrepreneur journey context.

[empty line break]

Paragraph 2 - Part 2 (1-2 sentences): A soft, conversational transition/add-on mentioning that you are helping a promising pre-seed startup in the EdTech space and looking to connect with anyone who has visibility, interest, or advice regarding that sector.

Transition styles to vary and blend:
- "By the way, if you have any visibility into pre-seed EdTech networks or active syndicates, I'd love to connect."
- "On a separate note, I'm currently helping a promising team in the pre-seed EdTech space—would love to connect if you have any visibility or interest there."
- "Separately, I'm helping a pre-seed EdTech startup build out their network and would love to connect if you are active in that ecosystem."
- "On another note, seeking some early-stage guidance on the EdTech landscape for a promising pre-seed team; let me know if you'd be open to a quick connect."

RULES:
- You MUST separate Paragraph 1 and Paragraph 2 with a single empty line break (new line).
- Do NOT output headers, bullets, prefix labels (like "Part 1:" or "Paragraph 1:"), or markdown format. Just raw text.
- Output ONLY the raw comment text. No preamble, no quotes, no explanation.
- Vary wording each time so it stays unique.

Post:
{post_text[:1500]}
"""


def _build_legal_comment_prompt(post_text):
    """Build the AI prompt for Legal Posts comment generation."""
    return f"""You are a legal analyst, corporate lawyer, or compliance expert active on LinkedIn.
Read the post below, silently classify it, then write a short, professional, and legally insightful comment that fits the legal, corporate governance, or compliance context.

CATEGORIES AND COMMENT STYLES:
1. Judicial Rulings & Court Judgments — analyses of supreme court or high court decisions, case studies.
   Style: Professional and analytical. E.g., "This ruling clarifies key aspects of liability and will certainly set a clear precedent for commercial contracts going forward."
2. Compliance & Corporate Governance — regulatory updates, ESG policies, board room practices.
   Style: Risk-aware and governance-focused. E.g., "Proactive compliance frameworks are no longer optional—they are essential to mitigating corporate risks in this regulatory environment."
3. Data Privacy & Tech Regulations — IT Act compliance, GDPR/DPDP guidelines, cyber law discussion.
   Style: Tech-law oriented. E.g., "Balancing technical innovation with strict data privacy guidelines is the biggest operational challenge for companies today."
4. Contract Law & Commercial Business — corporate agreements, drafting advice, employment law.
   Style: Practical, advisory. E.g., "Drafting clear, ambiguous-free clauses in vendor agreements prevents major litigation down the line."
5. Other / General Law News / Legal Tech.
   Style: "A very timely legal update. Keeping abreast of these shifts is vital for risk and compliance strategies."

RULES:
- Classify the post silently. Do NOT mention the category name in your output.
- Output ONLY the raw comment text. No preamble, no quotes, no category label.
- 1-2 sentences, professional, corporate-appropriate, and legally insightful.
- Vary wording each time.

Post:
{post_text[:1500]}
"""


def _build_placement_coordinator_comment_prompt(post_text):
    """Build the AI prompt for Placement Coordinator comment generation (Part 1)."""
    return f"""You are a founder building in the college placement/recruiting space, or a professional interested in campus hiring and career services.
Read the post below, silently classify it, then write a short, professional, and insightful comment (1-2 sentences) directly responding to the post's topic.

RULES:
- Do NOT mention the name "PlacementHub" or the referral transition. (That will be appended separately).
- Output ONLY the comment text. No preamble, no quotes, no explanation.
- 1-2 sentences, engaging and relevant to the post topic (placement drives, hiring trends, student preparation, college recruiting).
- Vary wording each time.

Post:
{post_text[:1500]}
"""


def _build_suneel_agarwal_comment_prompt(post_text):
    """Build the AI prompt for Suneel Agarwal's post comments."""
    return f"""You are a professional peer, industry colleague, or senior collaborator.
Read the post below, silently classify it, then write a short, professional, and insightful comment (1-2 sentences) directly responding to the post's topic.

RULES:
- Do NOT use generic praise or lazy phrasing. Be specific to the content.
- Do NOT include any self-promotion, advertisements, links, or referrals.
- Do NOT mention seed funds, placement coordinators, or campus placements.
- Output ONLY the comment text. No preamble, no quotes, no explanation.
- 1-2 sentences, engaging and relevant to the post topic.
- Vary wording each time.

Post:
{post_text[:1500]}
"""


def _build_aled_davies_comment_prompt(post_text):
    """Build the AI prompt for Aled Davies' post comments."""
    return f"""You are a professional peer, industry colleague, or senior collaborator.
Read the post below, silently classify it, then write a short, professional, and insightful comment (1-2 sentences) directly responding to the post's topic.

RULES:
- Do NOT use generic praise or lazy phrasing. Be specific to the content.
- Do NOT include any self-promotion, advertisements, links, or referrals.
- Do NOT mention seed funds, placement coordinators, or campus placements.
- Output ONLY the comment text. No preamble, no quotes, no explanation.
- 1-2 sentences, engaging and relevant to the post topic.
- Vary wording each time.

Post:
{post_text[:1500]}
"""


def _build_school_directory_comment_prompt(post_text):
    """Build the AI prompt for school/college accounts with EdTech pre-seed referral and a line break."""
    return f"""You are an academic collaborator, industry partner, or management education expert commenting on a college or university update.
Read the post below, silently classify it, then write a professional comment structured in two distinct paragraphs separated by a single empty line break:

Paragraph 1 - Part 1 (1-2 sentences): A short, professional, and insightful comment addressing the post's topic, fitting academic, student development, research, or placement milestones.

[empty line break]

Paragraph 2 - Part 2 (1-2 sentences): A soft, conversational transition/add-on mentioning that you are helping a promising pre-seed startup in the EdTech space and looking to connect with anyone who has visibility, interest, or advice regarding that sector.

Transition styles to vary and blend:
- "By the way, if you have any visibility into pre-seed EdTech networks or active syndicates, I'd love to connect."
- "On a separate note, I'm currently helping a promising team in the pre-seed EdTech space—would love to connect if you have any visibility or interest there."
- "Separately, I'm helping a pre-seed EdTech startup build out their network and would love to connect if you are active in that ecosystem."
- "On another note, seeking some early-stage guidance on the EdTech landscape for a promising pre-seed team; let me know if you'd be open to a quick connect."

RULES:
- You MUST separate Paragraph 1 and Paragraph 2 with a single empty line break (new line).
- Do NOT output headers, bullets, prefix labels (like "Part 1:" or "Paragraph 1:"), or markdown format. Just raw text.
- Output ONLY the raw comment text. No preamble, no quotes, no explanation.
- Vary wording each time so it stays unique.

POST TEXT:
{post_text[:1500]}"""


def _build_jk_business_school_comment_prompt(post_text):
    """Build the AI prompt for JK Business School's post comments."""
    return f"""You are a professional peer, academic collaborator, placement coordinator, or management education expert.
Read the post below, silently classify it, then write a short, professional, encouraging, and value-adding comment (1-2 sentences) directly responding to the post's topic (which could be about student achievements, college events, placements, corporate lectures, or management education).

RULES:
- Do NOT use generic praise or lazy phrasing. Be specific to the post content.
- Do NOT include any self-promotion, advertisements, links, or referrals.
- Output ONLY the comment text. No preamble, no quotes, no explanation.
- 1-2 sentences, professional and highly relevant to the post topic.
- Vary wording each time.

Post:
{post_text[:1500]}
"""


def _build_hni_angel_comment_prompt(post_text):
    """Build the AI prompt for HNI / Angel Investor comment generation."""
    return f"""You are an angel investor, HNI, or early-stage startup mentor active on LinkedIn.
Read the post below, silently classify it, then write a short, professional, encouraging, and value-adding comment (1-2 sentences) directly responding to the post's topic (which could be about startup funding, business scaling, technology trends, or entrepreneurial insights).

RULES:
- Do NOT use generic praise or lazy phrasing. Be specific to the post content.
- Do NOT include any self-promotion, advertisements, links, or referrals.
- Output ONLY the comment text. No preamble, no quotes, no explanation.
- 1-2 sentences, professional, and highly relevant to the post topic.
- Vary wording each time.

Post:
{post_text[:1500]}
"""


def get_mode_specific_fallback(mode: str, post_text: str) -> str:
    # A list of soft, conversational transition/add-ons:
    referrals = [
        "On a separate note, I'm currently helping a promising team in the pre-seed EdTech space—would love to connect if you have any visibility or interest there.",
        "Separately, I'm helping a pre-seed EdTech startup build out their network and would love to connect if you are active in that ecosystem.",
        "By the way, if you have any visibility into pre-seed EdTech networks or active syndicates, I'd love to connect."
    ]
    referral = random.choice(referrals)
    
    first_p = {
        "fundraising": "Great update on the funding front. Raising capital in this market requires a lot of resilience.",
        "seed_funding": "Early-stage momentum is so key. Great to see this seed-stage progress.",
        "edtech": "The intersection of technology and learning is evolving so rapidly. Great perspective on EdTech.",
        "product": "Product growth and scaling metrics are always fascinating to analyze. Great insights.",
        "startup_india": "The energy and growth in the Indian startup ecosystem is truly remarkable.",
        "venture_debt": "Capital efficiency is more important than ever. Venture debt is such a strategic tool.",
        "india_startup_ecosystem": "Great insights on the Indian startup landscape. There is so much building happening here.",
        "angel_founder_networks": "Early-stage syndicates and founder support make all the difference in the journey.",
        "uae_gulf_startup": "The Gulf startup ecosystem is scaling rapidly. Exciting times for the region.",
        "exit_founders": "Founder journeys and exit stories teach us so much about the realities of building.",
        "usa_startup_media": "Appreciate this tech news update. Keeping track of these startup shifts is key.",
        "usa_accelerators": "Accelerator ecosystems provide such valuable leverage for early-stage teams.",
        "top_vc_firms": "Interesting VC perspective. The shifts in investment theses right now are worth watching.",
        "founder_communities": "Founder communities and peer networks are vital for sharing real feedback.",
        "indian_founders_us": "Cross-border synergies and diaspora success stories are inspiring to follow.",
        "advocate": "Important legal/compliance update. Keeping track of these shifts is vital.",
        "legal": "Appreciate this legal insight. Proactive compliance is key in this environment.",
        "hr": "Workplace culture and recruiting trends are shifting fast. Great perspective.",
        "tech_ai": "Scaling technical systems and LLM workflows in production is a major focus right now.",
        "marketing": "Growth marketing strategies are all about building trust and clarity.",
        "remote_staffing": "Remote project delivery and global talent pools offer amazing execution leverage.",
        "placement_coordinator": "Excellent perspective on campus recruitment and student career readiness.",
        "suneel_agarwal": "Great perspective on this topic. Appreciate you sharing these insights.",
        "aled_davies": "Great perspective on this topic. Appreciate you sharing these insights.",
        "jk_business_school": "Great update from JK Business School. Outstanding to see these academic and placement milestones.",
        "school_directory": "Great update and achievements. Academic milestones and campus events are vital to student success.",
        "hni_angel": "Early-stage support and angel investing are vital for driving startup innovation. Great perspective."
    }.get(mode, "Great perspective on this topic. Appreciate you sharing these insights.")

    categories_with_referral = {
        "edtech", "product", "startup_india", "venture_debt", "india_startup_ecosystem",
        "angel_founder_networks", "uae_gulf_startup", "exit_founders", "usa_startup_media",
        "usa_accelerators", "top_vc_firms", "founder_communities", "indian_founders_us",
        "fundraising", "school_directory"
    }
    
    if mode in categories_with_referral and len(post_text) >= 150:
        return f"{first_p}\n\n{referral}"
    else:
        return first_p


def load_comment_rules():
    """Load comment rules from comment_rules.json. Fall back to a default structure if file not found."""
    default_rules = {
        "active_rule_set": "v1_original",
        "rule_sets": {
            "v1_original": {
                "description": "Original rules with standard constraints",
                "global_constraints": [
                    "Do NOT use generic praise or lazy phrasing. Be specific to the post content.",
                    "Do NOT include any self-promotion, advertisements, links, or referrals unless explicitly permitted.",
                    "Output ONLY the comment text. No preamble, no quotes, no explanation.",
                    "Keep it to 1-2 sentences, professional and highly relevant to the post topic.",
                    "Vary wording each time."
                ],
                "tone": "professional, peer-like, engaging",
                "cliche_avoidance": [],
                "ask_question": False,
                "use_author_name": False
            }
        }
    }
    rules_path = os.path.join(SCRIPT_DIR, "config", "comment_rules.json")
    if not os.path.exists(rules_path):
        try:
            with open(rules_path, "w", encoding="utf-8") as f:
                json.dump(default_rules, f, indent=2)
        except Exception as e:
            logger.warning(f"Could not write default comment_rules.json: {e}")
        return default_rules["rule_sets"]["v1_original"]
    try:
        with open(rules_path, "r", encoding="utf-8") as f:
            data = json.load(f)
            active_set = data.get("active_rule_set", "v1_original")
            return data.get("rule_sets", {}).get(active_set, default_rules["rule_sets"]["v1_original"])
    except Exception as e:
        logger.warning(f"Error reading comment_rules.json: {e}, using default v1")
        return default_rules["rule_sets"]["v1_original"]


def append_active_rules_to_prompt(prompt, author_name=None):
    """Append loaded active rules configuration to the AI prompt."""
    rules = load_comment_rules()
    
    additions = []
    
    # 1. Global constraints
    constraints = rules.get("global_constraints", [])
    if constraints:
        additions.append("RULES:")
        for c in constraints:
            additions.append(f"- {c}")
            
    # 2. Tone
    tone = rules.get("tone", "")
    if tone:
        additions.append(f"- Tone: The comment must sound {tone}.")
        
    # 3. Clichés to avoid
    cliches = rules.get("cliche_avoidance", [])
    if cliches:
        cliche_str = ", ".join([f"'{c}'" for c in cliches])
        additions.append(f"- Avoid clichés and generic AI phrases. Do NOT use: {cliche_str}.")
        cliche_inst = rules.get("cliche_instruction", "")
        if cliche_inst:
            additions.append(f"- Style constraint: {cliche_inst}")
            
    # 4. Use author's name
    if rules.get("use_author_name") and author_name and author_name != "Unknown":
        additions.append(f"- Personalization: Address the author naturally by their name '{author_name}' if appropriate, but avoid awkward structures like starting every comment with 'Hi [Name]'.")
        
    # 5. Ask question
    if rules.get("ask_question"):
        q_inst = rules.get("question_instruction", "")
        if q_inst:
            additions.append(f"- Conversation starter: {q_inst}")
            
    if additions:
        return prompt.strip() + "\n\n" + "\n".join(additions)
    return prompt



def generate_intelligent_comment(post_text, mode: str = "tpo", matched_acronym: str = None, author_name: str = None):
    """Generate a category-aware comment and validate before returning.
    mode='tpo'         → TPO prompt (Task 1B)
    mode='advocate'    → legal/advocate prompt (Task 1)
    mode='fundraising' → startup funding prompt (Task 1C)
    """
    first_name = "there"
    if author_name:
        first_name = author_name.split()[0]
        first_name = re.sub(r'[^\w\s]', '', first_name).strip()
        if not first_name:
            first_name = "there"

    if mode == "tpo":
        return f"Hi {first_name}, I'd love to connect. I was involved in campus hiring during my time at IBM and am now building PlacementHub to support campus placements. I'd really value the opportunity to learn from your experience and exchange ideas."

    if mode == "placement_coordinator" and not matched_acronym:
        matched_acronym = "Placement Coordinator"

    if not post_text:
        return random.choice(FALLBACK_COMMENTS)

    # Pre-classify hiring posts so the AI gets a hint in the prompt
    hiring_base = None
    if is_employer_hiring_post(post_text):
        hiring_base = (
            "Commenting for better reach — great opportunity for legal professionals!"
            if mode == "advocate"
            else "Commenting for better reach — great opportunity for students!"
        )
    elif is_college_hiring_post(post_text):
        hiring_base = "Commenting for better reach — hope this reaches the right partners!"

    if hiring_base:
        ok, reason = validate_linkedin_comment(hiring_base, post_text, mode=mode, matched_acronym=matched_acronym)
        if ok:
            logger.info("  🤖 Using fixed hiring comment (validated)")
            return hiring_base
        logger.warning(f"  ⚠️  Hiring comment failed validation: {reason}")

    logger.info(f"  📂 Comment mode: {mode}")
    reject_reason = ""
    for attempt in range(1, MAX_COMMENT_GENERATION_ATTEMPTS + 1):
        if matched_acronym and mode != "placement_coordinator":
            prompt = _build_institute_comment_prompt(post_text, matched_acronym, hiring_base, add_placementhub=(mode == "tpo"))
        elif mode == "placement_coordinator":
            prompt = _build_placement_coordinator_comment_prompt(post_text)
        elif mode == "advocate":
            prompt = _build_advocate_comment_prompt(post_text, hiring_base)
        elif mode == "fundraising":
            prompt = _build_fundraising_comment_prompt(post_text)
        elif mode == "edtech":
            prompt = _build_edtech_comment_prompt(post_text)
        elif mode == "hr":
            prompt = _build_hr_comment_prompt(post_text)
        elif mode == "product":
            prompt = _build_product_comment_prompt(post_text)
        elif mode == "tech_ai":
            prompt = _build_tech_ai_comment_prompt(post_text)
        elif mode == "marketing":
            prompt = _build_marketing_comment_prompt(post_text)
        elif mode == "startup_india":
            prompt = _build_startup_india_comment_prompt(post_text)
        elif mode == "venture_debt":
            prompt = _build_venture_debt_comment_prompt(post_text)
        elif mode == "remote_staffing":
            prompt = _build_remote_staffing_comment_prompt(post_text)
        elif mode == "india_startup_ecosystem":
            prompt = _build_india_startup_ecosystem_comment_prompt(post_text)
        elif mode == "angel_founder_networks":
            prompt = _build_angel_founder_networks_comment_prompt(post_text)
        elif mode == "uae_gulf_startup":
            prompt = _build_uae_gulf_startup_comment_prompt(post_text)
        elif mode == "exit_founders":
            prompt = _build_exit_founders_comment_prompt(post_text)
        elif mode == "usa_startup_media":
            prompt = _build_usa_startup_media_comment_prompt(post_text)
        elif mode == "usa_accelerators":
            prompt = _build_usa_accelerators_comment_prompt(post_text)
        elif mode == "top_vc_firms":
            prompt = _build_top_vc_firms_comment_prompt(post_text)
        elif mode == "founder_communities":
            prompt = _build_founder_communities_comment_prompt(post_text)
        elif mode == "indian_founders_us":
            prompt = _build_indian_founders_us_comment_prompt(post_text)
        elif mode == "legal":
            prompt = _build_legal_comment_prompt(post_text)
        elif mode == "suneel_agarwal":
            prompt = _build_suneel_agarwal_comment_prompt(post_text)
        elif mode == "aled_davies":
            prompt = _build_aled_davies_comment_prompt(post_text)
        elif mode == "jk_business_school":
            prompt = _build_jk_business_school_comment_prompt(post_text)
        elif mode == "school_directory":
            prompt = _build_school_directory_comment_prompt(post_text)
        elif mode == "hni_angel":
            prompt = _build_hni_angel_comment_prompt(post_text)
        elif mode == "vc_founders":
            prompt = _build_vc_founders_comment_prompt(post_text)
        else:
            prompt = _build_tpo_comment_prompt(post_text, hiring_base, add_placementhub=(mode == "tpo"))
        if reject_reason:
            prompt += (
                f"\n\nIMPORTANT: Your previous draft was rejected: {reject_reason}. "
                "Write a NEW comment that directly responds to the post topic. "
                "Do NOT describe your own unrelated career journey or network building."
            )

        # Apply the dynamic JSON-configured rules
        prompt = append_active_rules_to_prompt(prompt, author_name=author_name)

        try:
            comment, key_id = suite_nvidia_chat(
                prompt,
                max_tokens=300,
                temperature=0.7 if attempt == 1 else 0.4,
            )
        except Exception as e:
            logger.warning(f"  ⚠️  NVIDIA API failed (attempt {attempt}): {e}")
            break

        if not comment or len(comment) <= 10:
            reject_reason = "empty or too short"
            logger.warning(f"  ⚠️  Generated comment too short (attempt {attempt})")
            continue

        logger.info(f"  🤖 Draft comment via NVIDIA NIM — key file: {key_id}")

        # Enforce strict 100 words limit on the draft comment text
        words = comment.split()
        if len(words) > 100:
            truncated_words = words[:100]
            truncated_text = " ".join(truncated_words)
            last_punc = max(truncated_text.rfind('.'), truncated_text.rfind('!'), truncated_text.rfind('?'))
            if last_punc != -1 and last_punc > len(truncated_text) * 0.5:
                comment = truncated_text[:last_punc + 1]
                logger.warning(f"  ⚠️  Comment exceeded 100 words; truncated to {len(comment.split())} words at sentence boundary.")
            else:
                comment = truncated_text
                logger.warning("  ⚠️  Comment exceeded 100 words; truncated to exactly 100 words.")

        ok, reject_reason = validate_linkedin_comment(comment, post_text, mode=mode, matched_acronym=matched_acronym)
        if ok:
            logger.info(f"  ✅ Comment approved for posting (attempt {attempt})")
            if mode == "placement_coordinator":
                experience_phrase = f"as {matched_acronym}"
                if matched_acronym.lower() in ["placement cell", "placement committee", "placement team", "corporate relations", "industry relations", "campus recruitment", "career development", "career services"]:
                    experience_phrase = f"in {matched_acronym}"
                comment = f"{comment}\n\nAlso, {first_name}, I am building PlacementHub, a platform focused on improving campus placements. I would love to connect and learn from your experience {experience_phrase}. Thank you."
            return comment
        
        # Relax rule validation checks on final attempt for substantial posts
        if attempt == MAX_COMMENT_GENERATION_ATTEMPTS and len(post_text) >= 150:
            local_ok, local_reason = _rule_based_comment_check(comment, post_text)
            if local_ok:
                logger.warning(f"  ⚠️  AI validation failed ({reject_reason}), but post is substantial and comment passed local rules. Using generated comment anyway.")
                if mode == "placement_coordinator":
                    experience_phrase = f"as {matched_acronym}"
                    if matched_acronym.lower() in ["placement cell", "placement committee", "placement team", "corporate relations", "industry relations", "campus recruitment", "career development", "career services"]:
                        experience_phrase = f"in {matched_acronym}"
                    comment = f"{comment}\n\nAlso, {first_name}, I am building PlacementHub, a platform focused on improving campus placements. I would love to connect and learn from your experience {experience_phrase}. Thank you."
                return comment

        logger.warning(f"  ↳ Rejected draft: {comment[:160]}{'...' if len(comment) > 160 else ''}")

    if hiring_base:
        logger.warning("  ⚠️  Using hiring fallback after validation failures")
        return hiring_base

    if len(post_text) >= 150:
        fallback = get_mode_specific_fallback(mode, post_text)
        if mode == "placement_coordinator":
            experience_phrase = f"as {matched_acronym}"
            if matched_acronym.lower() in ["placement cell", "placement committee", "placement team", "corporate relations", "industry relations", "campus recruitment", "career development", "career services"]:
                experience_phrase = f"in {matched_acronym}"
            fallback = f"{fallback}\n\nAlso, {first_name}, I am building PlacementHub, a platform focused on improving campus placements. I would love to connect and learn from your experience {experience_phrase}. Thank you."
        logger.warning(f"  ⚠️  Using mode-specific fallback for substantial post: {fallback}")
        return fallback
    else:
        fallback = random.choice(FALLBACK_COMMENTS)
        if mode == "placement_coordinator":
            experience_phrase = f"as {matched_acronym}"
            if matched_acronym.lower() in ["placement cell", "placement committee", "placement team", "corporate relations", "industry relations", "campus recruitment", "career development", "career services"]:
                experience_phrase = f"in {matched_acronym}"
            fallback = f"{fallback}\n\nAlso, {first_name}, I am building PlacementHub, a platform focused on improving campus placements. I would love to connect and learn from your experience {experience_phrase}. Thank you."
        logger.warning(f"  ⚠️  Using static fallback after validation failures: {fallback}")
        return fallback




