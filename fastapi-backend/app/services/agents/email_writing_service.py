"""
Email Writing Agent Service - Generates audit-grounded, business-specific
personalized outreach emails using Groq LLM with a high-craft deterministic
audit-driven fallback, plus HTML rendering via the shared OrbiScout formatter.
"""

import re
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import urlparse

from app.core.config import settings
from app.services.email.formatter import format_outreach_email

EMAIL_AGENT_NAME = "OrbiScout Outreach Email Specialist"

EMAIL_AGENT_SYSTEM_INSTRUCTIONS = """
You are a senior B2B website-growth strategist writing bespoke outreach emails for OrbiScout.
Your job is to turn real website audit findings into concise, natural, high-trust emails that feel like a thoughtful human reviewed the prospect's site firsthand.

STRICT RULES:
1. Ground EVERY email in the prospect's actual business name, website URL/domain, industry/location (when given), and concrete audit findings provided in the prompt.
2. NEVER write generic filler ("I hope this email finds you well", "I wanted to reach out", "we are a leading agency", "take your business to the next level").
3. NEVER expose raw numeric score dumps like "SEO: 2.0/5, SSL: 5.0/5". Translate audit findings into crisp, business-level observations and practical fixes.
4. Structure the email clearly so a busy owner can scan it in 20 seconds:
   - Natural greeting & specific 1-sentence opener referencing their business and website.
   - Brief acknowledgment of 1-2 genuine strengths observed on their site (from high-scoring areas).
   - 2 to 3 concise bullet points covering actual website issues detected in the audit AND the concrete improvement opportunity for each.
   - Low-friction, polite closing CTA (e.g., offering to send the full 1-page audit breakdown or take a brief 10-minute call).
   - Clean sign-off using the sender details if provided.
5. Target 125-185 words. Keep tone professional, observant, natural, and genuinely helpful — never pushy or salesy.
6. Subject lines must be specific, natural, and under 62 characters:
   - SUBJECT LINE 1: Specific observation referencing business name + a real website finding.
   - SUBJECT LINE 2: Practical improvement/opportunity angle for the business website.
   - SUBJECT LINE 3: Short, direct, conversational question referencing the business name.

OUTPUT FORMAT (exact headings):
SUBJECT LINE 1: [subject]
SUBJECT LINE 2: [subject]
SUBJECT LINE 3: [subject]

EMAIL BODY:
[complete clean plain-text email body with bullet points using "- "]

PERSONALIZATION NOTE:
[1-2 sentences summarizing which real audit findings drove this email]
"""


def _clean_domain(website_url: Optional[str]) -> str:
    raw = (website_url or "").strip()
    if not raw:
        return ""
    parsed = urlparse(raw if "://" in raw else f"https://{raw}")
    host = (parsed.netloc or parsed.path).strip().lower()
    if host.startswith("www."):
        host = host[4:]
    return host.split("/")[0]


def _normalize_score_5(value: Any, default: float = 0.0) -> float:
    """Normalize a 0-5 or 0-100 score onto the 0-5 scale."""
    if value is None:
        return default
    try:
        num = float(value)
    except (TypeError, ValueError):
        return default
    if num > 5.0:
        return round(min(100.0, max(0.0, num)) / 20.0, 2)
    return round(min(5.0, max(0.0, num)), 2)


def analyze_audit_findings(
    *,
    business_name: str,
    website_url: str = "",
    seo_score: float = 0.0,
    ssl_score: float = 0.0,
    load_speed_score: float = 0.0,
    responsiveness_score: float = 0.0,
    social_links_score: float = 0.0,
    image_alt_score: float = 0.0,
    specific_issues: Optional[List[str]] = None,
    audit_details: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """
    Distill raw website audit scores, flaws, and detailed metrics into concrete
    human-readable strengths, website issues, and actionable improvement opportunities.
    """
    scores = {
        "ssl": _normalize_score_5(ssl_score),
        "load_speed": _normalize_score_5(load_speed_score),
        "responsiveness": _normalize_score_5(responsiveness_score),
        "seo": _normalize_score_5(seo_score),
        "image_alt": _normalize_score_5(image_alt_score),
        "social_links": _normalize_score_5(social_links_score),
    }

    details = audit_details or {}
    collected_issues: List[str] = []
    seen_lower = set()

    def _add_issue(text: str) -> None:
        cleaned = re.sub(r"\s+", " ", str(text or "")).strip().rstrip(".")
        if cleaned and cleaned.lower() not in seen_lower:
            seen_lower.add(cleaned.lower())
            collected_issues.append(cleaned)

    for raw in specific_issues or []:
        _add_issue(raw)

    for section_key in (
        "ssl_certificate", "ssl", "load_speed", "responsiveness",
        "seo_metadata", "seo", "image_alt_tags", "image_alt", "social_links",
    ):
        sec = details.get(section_key)
        if isinstance(sec, dict):
            for flaw in sec.get("flaws") or sec.get("issues") or []:
                _add_issue(flaw)

    for leak in details.get("leaks") or details.get("trust_leaks") or []:
        _add_issue(leak)

    strength_map = [
        ("ssl", "strong HTTPS/SSL security that immediately reassures visitors"),
        ("load_speed", "quick page load times that keep visitors engaged"),
        ("responsiveness", "a clean mobile-friendly layout across phone screens"),
        ("seo", "well-structured search metadata that helps local customers discover you"),
        ("image_alt", "properly tagged visual assets supporting accessibility and search"),
        ("social_links", "active social profile links that reinforce brand credibility"),
    ]

    issue_opportunity_catalog = [
        (
            "ssl",
            "SSL / HTTPS security gaps can trigger browser 'Not Secure' warnings",
            "Enforcing a valid SSL certificate and HTTPS redirects builds instant visitor trust",
            "SSL security",
        ),
        (
            "load_speed",
            "Slow page loading speed causes mobile visitors to bounce before exploring your services",
            "Compressing hero assets, deferring render-blocking scripts, and enabling caching can cut load times below 2 seconds",
            "page speed",
        ),
        (
            "responsiveness",
            "Mobile layout and tap-target friction make the site harder to navigate on phones",
            "Refining mobile spacing, responsive breakpoints, and thumb-friendly CTAs typically lifts mobile inquiries",
            "mobile experience",
        ),
        (
            "seo",
            "Incomplete on-page SEO metadata and heading hierarchy limit visibility on Google",
            "Tightening page titles, meta descriptions, and local keywords helps capture high-intent local search traffic",
            "search visibility",
        ),
        (
            "image_alt",
            "Missing descriptive image alt attributes reduce accessibility and image-search discovery",
            "Adding concise, keyword-relevant alt text across key imagery improves both accessibility and organic rankings",
            "image accessibility",
        ),
        (
            "social_links",
            "Missing or disconnected social media links leave brand proof off your homepage",
            "Linking your active social profiles cleanly in the header and footer gives first-time visitors immediate social proof",
            "social proof",
        ),
    ]

    strengths: List[str] = [desc for key, desc in strength_map if scores[key] >= 3.5]

    has_any_score = any(v > 0 for v in scores.values())
    findings: List[Dict[str, str]] = []
    primary_topic = "website improvements"

    ranked_weak: List[Tuple[float, str, str, str, str]] = []
    for key, issue_desc, opportunity_desc, short_topic in issue_opportunity_catalog:
        val = scores[key]
        if (has_any_score and val < 3.5) or (not has_any_score and key in ("load_speed", "seo", "responsiveness")):
            ranked_weak.append((val, key, issue_desc, opportunity_desc, short_topic))
    ranked_weak.sort(key=lambda item: item[0])

    used_specific = set()
    category_keywords = {
        "ssl": ("ssl", "https", "certificate", "secure", "http"),
        "load_speed": ("speed", "load", "slow", "ttfb", "second", "ms", "kb", "mb", "compress", "cache"),
        "responsiveness": ("mobile", "responsive", "viewport", "screen", "tap", "width"),
        "seo": ("seo", "meta", "title", "h1", "heading", "description", "sitemap", "robots", "canonical"),
        "image_alt": ("alt", "image", "img"),
        "social_links": ("social", "facebook", "instagram", "linkedin", "twitter", "youtube"),
    }

    for val, key, issue_desc, opportunity_desc, short_topic in ranked_weak[:3]:
        if primary_topic == "website improvements":
            primary_topic = short_topic

        matched_specific = None
        kws = category_keywords.get(key, ())
        for idx, sp in enumerate(collected_issues):
            if idx not in used_specific and any(kw in sp.lower() for kw in kws):
                matched_specific = sp
                used_specific.add(idx)
                break

        observation = matched_specific if matched_specific else issue_desc
        findings.append({
            "category": key,
            "topic": short_topic,
            "score": f"{val:.1f}/5",
            "observation": observation,
            "opportunity": opportunity_desc,
            "bullet": f"{observation} — {opportunity_desc}.",
        })

    for idx, sp in enumerate(collected_issues):
        if idx in used_specific:
            continue
        if len(findings) >= 3:
            break
        findings.append({
            "category": "detected_issue",
            "topic": "website performance",
            "score": "",
            "observation": sp,
            "opportunity": "Addressing this removes friction for visitors ready to inquire or book",
            "bullet": f"{sp} — addressing this removes friction for visitors ready to inquire or book.",
        })

    if not findings:
        findings = [
            {
                "category": "conversion",
                "topic": "conversion clarity",
                "score": "",
                "observation": "Your technical foundation is already solid, with room to sharpen above-the-fold conversion cues",
                "opportunity": "Adding a clearer primary call-to-action and trust cues near the top can turn more existing traffic into inquiries",
                "bullet": "Strong technical foundation with room to tighten above-the-fold calls-to-action and trust cues to capture more inquiries.",
            },
            {
                "category": "seo",
                "topic": "local search capture",
                "score": "",
                "observation": "Expanding service-specific metadata and structured schema can unlock additional local search impressions",
                "opportunity": "Targeted local SEO refinements help outperform nearby competitors without extra ad spend",
                "bullet": "Expanding service-specific metadata and local schema can capture additional high-intent local search traffic.",
            },
        ]
        primary_topic = "conversion quick wins"

    return {
        "domain": _clean_domain(website_url),
        "scores": scores,
        "strengths": strengths,
        "findings": findings[:3],
        "specific_issues": collected_issues[:6],
        "primary_topic": primary_topic,
    }


class EmailWritingAgent:
    """Agent that generates audit-grounded, personalized outreach emails."""

    def __init__(self):
        self.groq_api_key = settings.GROQ_API_KEY

    def _get_groq_client(self):
        """Get Groq client if API key is configured."""
        if not self.groq_api_key:
            return None
        from groq import Groq
        return Groq(api_key=self.groq_api_key)

    def _build_user_prompt(
        self,
        business_name: str,
        website_url: str,
        analysis: Dict[str, Any],
        industry: Optional[str] = None,
        location: Optional[str] = None,
        target_audience: Optional[str] = None,
        business_goal: Optional[str] = None,
        additional_notes: Optional[str] = None,
        sender_name: Optional[str] = None,
        sender_company: Optional[str] = None,
        services_offered: Optional[str] = None,
        tone: Optional[str] = "professional",
    ) -> str:
        """Build a detailed, audit-grounded prompt for LLM generation."""
        scores = analysis["scores"]
        strengths = analysis["strengths"]
        findings = analysis["findings"]

        strengths_block = (
            "\n".join(f"- {s}" for s in strengths[:2])
            if strengths
            else "- Clear brand presence online"
        )
        findings_block = "\n".join(
            f"- Observation: {f['observation']} | Improvement Opportunity: {f['opportunity']}"
            for f in findings
        )
        specific_block = ""
        if analysis["specific_issues"]:
            specific_block = "\nRAW DETECTED WEBSITE ISSUES:\n" + "\n".join(
                f"- {item}" for item in analysis["specific_issues"]
            )

        sender_line = f"{sender_name or 'OrbiScout Team'}" + (
            f" ({sender_company})" if sender_company else ""
        )

        prompt = (
            "Write a personalized, audit-based B2B outreach email for the following business.\n\n"
            "PROSPECT PROFILE:\n"
            f"- Business Name: {business_name}\n"
            f"- Website URL: {website_url or 'Not provided'}\n"
            f"- Domain: {analysis['domain'] or 'N/A'}\n"
            f"- Industry: {industry or 'Local Business'}\n"
            f"- Location: {location or 'Not specified'}\n"
            f"- Target Audience: {target_audience or 'prospective customers'}\n"
            f"- Primary Goal: {business_goal or 'convert more website visitors into qualified leads'}\n\n"
            "ACTUAL WEBSITE AUDIT STRENGTHS (praise naturally, NO raw scores):\n"
            f"{strengths_block}\n\n"
            "ACTUAL WEBSITE AUDIT FINDINGS & IMPROVEMENT OPPORTUNITIES (weave 2-3 into scannable bullets):\n"
            f"{findings_block}\n"
            f"{specific_block}\n\n"
            "INTERNAL AUDIT SCORES REFERENCE (do not print raw /5 numbers in the email):\n"
            f"- SEO: {scores['seo']}/5 | SSL: {scores['ssl']}/5 | Load Speed: {scores['load_speed']}/5 | "
            f"Mobile Responsiveness: {scores['responsiveness']}/5 | Social Links: {scores['social_links']}/5 | "
            f"Image Alt Tags: {scores['image_alt']}/5\n\n"
            "SENDER & TONE:\n"
            f"- Sender: {sender_line}\n"
            f"- Services Offered: {services_offered or 'Website optimization, SEO, and conversion design'}\n"
            f"- Tone: {tone or 'professional'}\n"
        )

        if additional_notes:
            prompt += f"- Additional Context: {additional_notes}\n"

        prompt += (
            "\nReturn EXACTLY using the headings:\n"
            "SUBJECT LINE 1: ...\n"
            "SUBJECT LINE 2: ...\n"
            "SUBJECT LINE 3: ...\n\n"
            "EMAIL BODY:\n"
            "...\n\n"
            "PERSONALIZATION NOTE:\n"
            "..."
        )
        return prompt

    def _build_deterministic_email(
        self,
        *,
        business_name: str,
        website_url: str,
        analysis: Dict[str, Any],
        industry: Optional[str] = None,
        location: Optional[str] = None,
        sender_name: Optional[str] = None,
        sender_company: Optional[str] = None,
        tone: Optional[str] = "professional",
    ) -> Dict[str, Any]:
        """
        High-craft deterministic fallback that uses the business profile and REAL
        website audit findings whenever no LLM key is set or the LLM call fails.
        """
        biz = (business_name or "your business").strip()
        domain = analysis["domain"]
        site_ref = domain or (website_url.strip() if website_url else f"{biz}'s website")
        topic = analysis["primary_topic"]
        strengths = analysis["strengths"]
        findings = analysis["findings"]

        loc_clause = f" in {location}" if location else ""
        ind_clause = f" ({industry})" if industry else ""

        subject_lines = [
            f"Quick note on {biz}'s {topic}",
            f"{len(findings)} website wins we spotted for {biz}",
            f"Reviewed {site_ref} — quick improvement ideas",
        ]

        opener = (
            f"I spent a few minutes reviewing {biz}'s website ({site_ref}){loc_clause}"
            + (f" while looking at {industry.lower()} websites" if industry else "")
            + " and ran a quick technical & UX audit."
        )

        if strengths:
            praise_part = (
                f"You already have a solid foundation in place — especially {strengths[0]}"
                + (f" and {strengths[1]}." if len(strengths) > 1 else ".")
            )
        else:
            praise_part = (
                f"You've clearly put real care into building {biz}'s brand{ind_clause}, "
                "and a few targeted technical fixes could help your site turn more visitors into inquiries."
            )

        bullets = "\n".join(f"- {item['bullet']}" for item in findings)

        if (tone or "").lower() in ("casual", "friendly"):
            closing = (
                f"Happy to send over the short 1-page audit breakdown for {biz} — or jump on a quick "
                "10-minute call this week to walk through the highest-impact fixes. Would either be useful?"
            )
        else:
            closing = (
                f"I put together a brief summary of these findings for {biz} along with practical next steps. "
                "Would you like me to share it over, or would a quick 10-minute call later this week make sense?"
            )

        sig_name = (sender_name or "").strip()
        if sig_name.lower() in ("", "your name"):
            sig_name = "OrbiScout Team"
        sig_company = (sender_company or "").strip()
        if sig_company.lower() in ("", "your company"):
            sig_company = ""

        signoff = f"Best regards,\n{sig_name}" + (f"\n{sig_company}" if sig_company else "")

        body = (
            f"Hi {biz} team,\n\n"
            f"{opener} {praise_part}\n\n"
            f"A few specific opportunities stood out from our audit of {site_ref}:\n"
            f"{bullets}\n\n"
            f"{closing}\n\n"
            f"{signoff}"
        )

        note_topics = ", ".join(f["topic"] for f in findings)
        personalization_note = (
            f"Tailored directly to {biz} ({site_ref}) using live audit findings focused on {note_topics}."
        )

        highlights = [f["bullet"] for f in findings]
        html_body = format_outreach_email(
            subject=subject_lines[0],
            body=body,
            sender_name=sig_name,
            sender_company=sig_company or "OrbiScout",
            business_name=biz,
            audit_highlights=highlights,
        )

        return {
            "subject_lines": subject_lines,
            "subject": subject_lines[0],
            "email_body": body,
            "html_body": html_body,
            "personalization_note": personalization_note,
            "audit_findings": findings,
            "word_count": len(body.split()),
            "generated_at": datetime.utcnow().isoformat(),
            "source": "audit_fallback",
        }

    def generate_email(
        self,
        business_name: str,
        website_url: str,
        seo_score: float = 0.0,
        ssl_score: float = 0.0,
        load_speed_score: float = 0.0,
        responsiveness_score: float = 0.0,
        social_links_score: float = 0.0,
        image_alt_score: float = 0.0,
        industry: Optional[str] = None,
        location: Optional[str] = None,
        target_audience: Optional[str] = None,
        business_goal: Optional[str] = None,
        specific_issues: Optional[List[str]] = None,
        additional_notes: Optional[str] = None,
        audit_details: Optional[Dict[str, Any]] = None,
        sender_name: Optional[str] = None,
        sender_company: Optional[str] = None,
        services_offered: Optional[str] = None,
        tone: Optional[str] = "professional",
    ) -> Dict[str, Any]:
        """Generate a personalized, audit-grounded outreach email (LLM with deterministic audit fallback)."""
        analysis = analyze_audit_findings(
            business_name=business_name,
            website_url=website_url,
            seo_score=seo_score,
            ssl_score=ssl_score,
            load_speed_score=load_speed_score,
            responsiveness_score=responsiveness_score,
            social_links_score=social_links_score,
            image_alt_score=image_alt_score,
            specific_issues=specific_issues,
            audit_details=audit_details,
        )

        client = self._get_groq_client()
        if client is not None:
            user_prompt = self._build_user_prompt(
                business_name=business_name,
                website_url=website_url,
                analysis=analysis,
                industry=industry,
                location=location,
                target_audience=target_audience,
                business_goal=business_goal,
                additional_notes=additional_notes,
                sender_name=sender_name,
                sender_company=sender_company,
                services_offered=services_offered,
                tone=tone,
            )
            response_text = None
            for model_name in ("openai/gpt-oss-120b", "openai/gpt-oss-20b", "llama-3.3-70b-versatile"):
                try:
                    completion = client.chat.completions.create(
                        model=model_name,
                        messages=[
                            {"role": "system", "content": EMAIL_AGENT_SYSTEM_INSTRUCTIONS},
                            {"role": "user", "content": user_prompt},
                        ],
                    )
                    content = (completion.choices[0].message.content or "").strip()
                    if content:
                        response_text = content
                        break
                except Exception:
                    continue

            if response_text:
                parsed = self._parse_response(response_text)
                if parsed.get("email_body"):
                    if not parsed["subject_lines"]:
                        parsed["subject_lines"] = [
                            f"Quick note on {business_name}'s {analysis['primary_topic']}",
                            f"Website audit insights for {business_name}",
                            f"Quick idea for {business_name}'s site",
                        ]
                    parsed["subject"] = parsed["subject_lines"][0]
                    parsed["audit_findings"] = analysis["findings"]
                    parsed["source"] = "llm"
                    parsed["html_body"] = format_outreach_email(
                        subject=parsed["subject"],
                        body=parsed["email_body"],
                        sender_name=sender_name or "",
                        sender_company=sender_company or "OrbiScout",
                        business_name=business_name,
                        audit_highlights=[f["bullet"] for f in analysis["findings"]],
                    )
                    return parsed

        return self._build_deterministic_email(
            business_name=business_name,
            website_url=website_url,
            analysis=analysis,
            industry=industry,
            location=location,
            sender_name=sender_name,
            sender_company=sender_company,
            tone=tone,
        )

    def generate_reply(self, chat_history: List[Dict[str, str]], prompt_instruction: str) -> str:
        """Generate an email reply based on conversation history and user instruction."""
        client = self._get_groq_client()
        if client is not None:
            system_instruction = (
                "You are OrbiScout Outreach Email Specialist. "
                "Write a clear, natural reply to the prospect based on the conversation history. "
                "Follow the user's exact instruction for this reply. "
                "Return ONLY the plain text email body. DO NOT include subject lines, headers, or any conversational wrapper. "
                "Keep it warm, professional, plain-text without markdown, and concise."
            )
            messages = [{"role": "system", "content": system_instruction}]
            history_text = "CONVERSATION HISTORY:\n\n"
            for msg in chat_history[-6:]:
                sender = "Me" if msg.get("direction") == "outbound" else "Prospect"
                history_text += f"From: {sender}\nMessage:\n{msg.get('body', '')}\n\n---\n\n"
            messages.append({"role": "user", "content": history_text})
            messages.append({
                "role": "user",
                "content": f"Write a reply based on this instruction: {prompt_instruction}\n\nProvide ONLY the final email body text.",
            })
            for model_name in ("openai/gpt-oss-120b", "openai/gpt-oss-20b", "llama-3.3-70b-versatile"):
                try:
                    completion = client.chat.completions.create(model=model_name, messages=messages)
                    content = (completion.choices[0].message.content or "").strip()
                    if content:
                        return content
                except Exception:
                    continue

        instruction = (prompt_instruction or "follow up politely and offer a quick call").strip()
        return (
            "Hi there,\n\n"
            "Thanks for getting back to me. "
            f"Following up on your note ({instruction}) — happy to share more details or hop on a brief 10-minute call whenever works best for you.\n\n"
            "Best regards"
        )

    def _parse_response(self, response_text: str) -> Dict[str, Any]:
        """Parse the AI response into structured fields."""
        result = {
            "subject_lines": [],
            "email_body": "",
            "personalization_note": "",
            "word_count": 0,
            "generated_at": datetime.utcnow().isoformat(),
        }

        subject_patterns = (
            r"SUBJECT LINE 1:\s*(.+)",
            r"SUBJECT LINE 2:\s*(.+)",
            r"SUBJECT LINE 3:\s*(.+)",
        )
        for pattern in subject_patterns:
            match = re.search(pattern, response_text, re.IGNORECASE)
            if match:
                subject = match.group(1).strip().strip("\"'")
                if subject:
                    result["subject_lines"].append(subject)

        body_match = re.search(
            r"EMAIL BODY:\s*(.+?)(?=PERSONALIZATION NOTE:|$)",
            response_text,
            re.DOTALL | re.IGNORECASE,
        )
        if body_match:
            result["email_body"] = body_match.group(1).strip()
        else:
            lines = response_text.split("\n")
            email_start = False
            email_lines = []
            for line in lines:
                if "EMAIL BODY" in line.upper():
                    email_start = True
                    continue
                if "PERSONALIZATION NOTE" in line.upper():
                    email_start = False
                    continue
                if email_start:
                    email_lines.append(line)
            result["email_body"] = "\n".join(email_lines).strip()

        note_match = re.search(
            r"PERSONALIZATION NOTE:\s*(.+?)$",
            response_text,
            re.DOTALL | re.IGNORECASE,
        )
        if note_match:
            result["personalization_note"] = note_match.group(1).strip()

        result["word_count"] = len(result["email_body"].split())
        return result

    def generate_email_from_audit_and_business_data(
        self, audit_data: Dict[str, Any], business_data: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Generate email using combined audit and business data."""
        scores = audit_data.get("scores", {})
        specific_issues = []
        details = audit_data.get("details", {}) or audit_data
        for category, data in details.items():
            if isinstance(data, dict):
                flaws = data.get("flaws", []) or data.get("issues", [])
                specific_issues.extend(flaws)

        return self.generate_email(
            business_name=business_data.get("business_name", "Unknown Business"),
            website_url=business_data.get("website_url", ""),
            seo_score=scores.get("seo", 0.0),
            ssl_score=scores.get("ssl", 0.0),
            load_speed_score=scores.get("load_speed", 0.0),
            responsiveness_score=scores.get("responsiveness", 0.0),
            social_links_score=scores.get("social_links", 0.0),
            image_alt_score=scores.get("image_alt", 0.0),
            industry=business_data.get("industry"),
            location=business_data.get("location"),
            target_audience=business_data.get("target_audience"),
            specific_issues=specific_issues,
            audit_details=details,
        )
