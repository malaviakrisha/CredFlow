"""Deterministic OCR & Document Extraction Parser (Zero-LLM Math, Heuristics + Layout Analysis)."""

import io
import re
from datetime import datetime
from decimal import Decimal, ROUND_HALF_UP
from typing import Any, Dict, List, Optional, Tuple

# Try to import pypdf for native PDF layer extraction
try:
    import pypdf
except ImportError:
    pypdf = None

# Try to import fitz (PyMuPDF)
try:
    import fitz
except Exception:
    fitz = None

# Try to import pytesseract
try:
    import pytesseract
    from PIL import Image
except Exception:
    pytesseract = None
    Image = None


class OCRParser:
    """Extracts candidate structured metadata from invoices and receipts deterministically."""

    PARSER_VERSION = "credflow-ocr-v1.1"
    MAX_PDF_PAGES = 3
    MAX_IMAGE_PIXELS = 16_000_000
    MAX_TEXT_CHARS = 50_000
    OCR_TIMEOUT_SECONDS = 5

    @classmethod
    def _ocr_image(cls, image, warnings: List[str]) -> str:
        if pytesseract is None or Image is None:
            warnings.append("Tesseract is not installed. Enter values manually or install it and retry.")
            return ""
        if image.width * image.height > cls.MAX_IMAGE_PIXELS:
            warnings.append("This image is too large for OCR. Resize it or enter values manually.")
            return ""
        try:
            return pytesseract.image_to_string(image, timeout=cls.OCR_TIMEOUT_SECONDS)
        except Exception:
            warnings.append("OCR was unavailable or timed out. Enter values manually or retry.")
            return ""

    @classmethod
    def extract_text(cls, content: bytes, mime_type: str) -> Tuple[str, List[str]]:
        """Try native PDF text, then use bounded local OCR for blank/scanned pages."""
        warnings: List[str] = []
        pages: List[str] = []
        if mime_type == "application/pdf":
            truncated = False
            if pypdf is not None:
                try:
                    reader = pypdf.PdfReader(io.BytesIO(content))
                    truncated = len(reader.pages) > cls.MAX_PDF_PAGES
                    pages = [
                        (reader.pages[index].extract_text() or "")[:cls.MAX_TEXT_CHARS]
                        for index in range(min(len(reader.pages), cls.MAX_PDF_PAGES))
                    ]
                except Exception:
                    warnings.append("The primary PDF text reader could not read this file.")
            if (not pages or any(not page.strip() for page in pages)) and fitz is not None:
                try:
                    with fitz.open(stream=content, filetype="pdf") as doc:
                        truncated = truncated or len(doc) > cls.MAX_PDF_PAGES
                        for index in range(min(len(doc), cls.MAX_PDF_PAGES)):
                            existing = pages[index] if index < len(pages) else ""
                            if existing.strip():
                                continue
                            page = doc[index]
                            text = page.get_text()[:cls.MAX_TEXT_CHARS]
                            if not text.strip() and Image is not None and pytesseract is not None:
                                ratio = min(2.0, 1600 / max(page.rect.width, page.rect.height, 1))
                                pix = page.get_pixmap(matrix=fitz.Matrix(ratio, ratio), alpha=False,
                                                      colorspace=fitz.csRGB)
                                with Image.frombytes("RGB", (pix.width, pix.height), pix.samples) as image:
                                    text = cls._ocr_image(image, warnings)
                            if index < len(pages):
                                pages[index] = text[:cls.MAX_TEXT_CHARS]
                            else:
                                pages.append(text[:cls.MAX_TEXT_CHARS])
                except Exception:
                    warnings.append("The scanned PDF could not be rendered for OCR.")
            if truncated:
                warnings.append(f"Only the first {cls.MAX_PDF_PAGES} PDF pages are checked. Verify the remaining pages manually.")
            if not any(page.strip() for page in pages):
                warnings.append("No PDF text could be read. Use manual entry or retry with a clearer scan and local Tesseract.")
        elif mime_type.startswith("image/"):
            if Image is None:
                warnings.append("Image OCR dependencies are unavailable. Enter values manually.")
            else:
                try:
                    with Image.open(io.BytesIO(content)) as image:
                        pages.append(cls._ocr_image(image, warnings)[:cls.MAX_TEXT_CHARS])
                except Exception:
                    warnings.append("The image could not be opened for OCR.")
        return "\n".join(pages).strip()[:cls.MAX_TEXT_CHARS], list(dict.fromkeys(warnings))

    @classmethod
    def normalize_date(cls, date_str: str) -> Optional[str]:
        """Normalize extracted date string to ISO YYYY-MM-DD."""
        date_str = date_str.strip()
        slash_date = re.fullmatch(r"(\d{1,2})/(\d{1,2})/\d{4}", date_str)
        if slash_date:
            first, second = map(int, slash_date.groups())
            if 1 <= first <= 12 and 1 <= second <= 12 and first != second:
                return None
        formats = [
            "%Y-%m-%d",
            "%d-%m-%Y",
            "%m/%d/%Y",
            "%d/%m/%Y",
            "%Y/%m/%d",
            "%d.%m.%Y",
            "%d %b %Y",
            "%d %B %Y",
            "%b %d, %Y",
            "%B %d, %Y",
        ]
        for fmt in formats:
            try:
                dt = datetime.strptime(date_str, fmt)
                return dt.strftime("%Y-%m-%d")
            except ValueError:
                continue
        return None

    @classmethod
    def normalize_amount(cls, amount_str: str) -> Optional[Decimal]:
        """Clean and parse monetary amount into exact Decimal."""
        try:
            # Remove currency symbols and whitespace
            cleaned = re.sub(r"[^\d.]", "", amount_str.replace(",", ""))
            if cleaned:
                return Decimal(cleaned).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        except Exception:
            pass
        return None

    @classmethod
    def parse(cls, content: bytes, mime_type: str) -> Dict[str, Any]:
        """Perform deterministic heuristic regex and pattern analysis on document text."""
        raw_text, warnings = cls.extract_text(content, mime_type)

        confidence_factors: List[float] = []
        if not raw_text:
            warnings.append("No values were extracted; enter and verify the fields manually.")
        ambiguous_dates = re.findall(r"\b\d{1,2}/\d{1,2}/\d{4}\b", raw_text)
        if any(cls.normalize_date(candidate) is None for candidate in ambiguous_dates):
            warnings.append("A numeric date is ambiguous; confirm the correct date from the document.")

        # 1. Invoice Number Extraction
        invoice_number = None
        inv_match = re.search(
            r"(?i)\b(?:invoice\s*(?:no|number|#)|inv\s*#|number)[\s:.-]*([A-Z0-9-]{3,30})",
            raw_text,
        )
        if inv_match:
            cand = inv_match.group(1).strip()
            if cand.upper() not in ["INVOICE", "INVOICES", "BILL", "RECEIPT"]:
                invoice_number = cand
                confidence_factors.append(0.20)
        
        if not invoice_number:
            # Fallback search for patterns like INV-2026-0045 directly
            direct_inv = re.search(r"\b([A-Z]{2,6}[-_]\d{2,6}[-_]\d{2,6})\b", raw_text)
            if direct_inv:
                invoice_number = direct_inv.group(1).strip()
                confidence_factors.append(0.20)
            else:
                warnings.append("Candidate invoice number could not be detected with high confidence.")

        # 2. Issue Date & Due Date Extraction
        issue_date = None
        due_date = None

        # Try labeled dates first (e.g. Date: December 5, 2026, Due: December 20, 2026)
        date_lbl_match = re.search(
            r"(?im)^\s*(?:issue\s*date|invoice\s*date|date)[\s:.-]*([A-Za-z]+\s+\d{1,2},?\s+\d{4}|\d{1,2}[-/.]\d{1,2}[-/.]\d{2,4}|\d{4}[-/.]\d{1,2}[-/.]\d{1,2})",
            raw_text,
        )
        if date_lbl_match:
            norm = cls.normalize_date(date_lbl_match.group(1))
            if norm:
                issue_date = norm
                confidence_factors.append(0.20)

        due_lbl_match = re.search(
            r"(?i)\b(?:due|due\s*date)[\s:.-]*([A-Za-z]+\s+\d{1,2},?\s+\d{4}|\d{1,2}[-/.]\d{1,2}[-/.]\d{2,4}|\d{4}[-/.]\d{1,2}[-/.]\d{1,2})",
            raw_text,
        )
        if due_lbl_match:
            norm = cls.normalize_date(due_lbl_match.group(1))
            if norm:
                due_date = norm
                confidence_factors.append(0.10)

        # 3. Total Amount Extraction
        total_amount: Optional[Decimal] = None
        # Match ₹, $, €, £, or OCR misreads of ₹ like %, F, z, etc. followed by amount
        total_match = re.search(
            r"(?i)\b(?:total\s*(?:amount\s*(?:due)?)?|grand\s*total|net\s*payable|amount\s*due|balance\s*due)[\s:₹$€£%#*a-zA-Z]*([0-9,]+(?:\.[0-9]{2})?)",
            raw_text,
        )
        if total_match:
            total_amount = cls.normalize_amount(total_match.group(1))
            if total_amount and total_amount > Decimal("0.00"):
                confidence_factors.append(0.30)

        if not total_amount:
            # Fallback pattern for total
            alt_total = re.search(
                r"(?i)\b(?:total|grand\s*total)[\s:₹$€£%#*a-zA-Z]*([0-9,]+(?:\.[0-9]{2})?)",
                raw_text,
            )
            if alt_total:
                total_amount = cls.normalize_amount(alt_total.group(1))
                if total_amount and total_amount > Decimal("0.00"):
                    confidence_factors.append(0.15)

        if not total_amount:
            warnings.append("Document total amount could not be automatically determined.")

        # 4. Subtotal & Tax Extraction
        subtotal: Optional[Decimal] = None
        tax_amount: Optional[Decimal] = None

        sub_match = re.search(
            r"(?i)(?:subtotal|sub-total)[\s:₹$€£]*([0-9,]+\.[0-9]{2})",
            raw_text,
        )
        if sub_match:
            subtotal = cls.normalize_amount(sub_match.group(1))
            confidence_factors.append(0.10)

        tax_match = re.search(
            r"(?i)(?:tax|gst|vat|sales\s*tax)[\s:₹$€£]*([0-9,]+\.[0-9]{2})",
            raw_text,
        )
        if tax_match:
            tax_amount = cls.normalize_amount(tax_match.group(1))
            confidence_factors.append(0.10)

        # 5. Vendor / Entity Candidate
        vendor_name: Optional[str] = None
        lines = [line.strip() for line in raw_text.splitlines() if line.strip()]
        for line in lines:
            # Skip OCR artifacts, very short noise, or generic invoice headers
            clean_line = re.sub(r"[^\w\s.,&-]", "", line).strip()
            if not clean_line or len(clean_line) < 3:
                continue
            lower_line = clean_line.lower()
            if any(kw in lower_line for kw in ["invoice", "tax", "date", "due", "page", "total", "phone", "email", "description", "hours", "rate", "amount", "payment", "thank you", "subtotal"]):
                continue
            # If the line contains 'Bill To:' or 'Number:', extract the leading vendor name
            if "bill to" in lower_line:
                clean_line = re.split(r"(?i)\bbill\s*to\b", clean_line)[0].strip()
            if "number:" in lower_line:
                clean_line = re.split(r"(?i)\bnumber\b", clean_line)[0].strip()
            if clean_line and len(clean_line) >= 3:
                vendor_name = clean_line
                confidence_factors.append(0.10)
                break

        # Calculate overall confidence score (0.00 to 1.00)
        confidence_score = Decimal(str(sum(confidence_factors))).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP
        )
        if confidence_score > Decimal("1.00"):
            confidence_score = Decimal("1.00")

        currencies = set(re.findall(r"\b(?:INR|USD|EUR|GBP|AUD|CAD|JPY|SGD|AED|NZD|CHF|CNY)\b", raw_text, re.I))
        currencies = {code.upper() for code in currencies}
        for symbol, code in (("₹", "INR"), ("€", "EUR"), ("£", "GBP")):
            if symbol in raw_text:
                currencies.add(code)
        currency = next(iter(currencies)) if len(currencies) == 1 else None
        if issue_date is None:
            warnings.append("Issue/incurred date was not confirmed by OCR.")
        if due_date is None:
            warnings.append("Due date was not confirmed by OCR.")
        if tax_amount is None:
            warnings.append("No tax amount was confirmed; check the document before choosing an invoice mode.")
        if currency is None:
            warnings.append("Currency was missing or ambiguous; choose the correct code.")
        extracted_data = {
            "vendor_name": vendor_name,
            "invoice_number": invoice_number,
            "issue_date": issue_date,
            "due_date": due_date,
            "total_amount": str(total_amount) if total_amount is not None else None,
            "subtotal": str(subtotal) if subtotal is not None else None,
            "tax_amount": str(tax_amount) if tax_amount is not None else None,
            "currency": currency,
            "raw_text_length": len(raw_text),
        }
        return {
            "extracted_data": extracted_data,
            "warnings": list(dict.fromkeys(warnings)),
            "confidence_score": confidence_score if raw_text else None,
            "parser_version": cls.PARSER_VERSION,
        }
