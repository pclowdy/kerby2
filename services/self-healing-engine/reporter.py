import asyncio
import io
import logging
from reportlab.lib.pagesizes import letter
from reportlab.lib import colors
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer
from reportlab.lib.styles import getSampleStyleSheet

logger = logging.getLogger(__name__)

class IncidentReporter:
    def __init__(self, incident_log: list, lock: asyncio.Lock):
        self.incident_log = incident_log
        self.lock = lock

    async def generate_pdf(self) -> bytes:
        """Generates a PDF report of incident logs."""
        buffer = io.BytesIO()
        doc = SimpleDocTemplate(buffer, pagesize=letter)
        styles = getSampleStyleSheet()
        elements = []

        title = Paragraph("NEXUS Self-Healing Incident Report", styles['Title'])
        elements.append(title)
        elements.append(Spacer(1, 12))

        # Safely copy logs to avoid race conditions during PDF geeneration
        async with self.lock:
            logs = list(self.incident_log)

        if not logs:
            elements.append(Paragraph("No incidents recorded.", styles['Normal']))
        else:
            data = [["Timestamp", "App", "Action", "Details"]]
            for log in logs:
                data.append([
                    log.get("timestamp", ""),
                    log.get("app", ""),
                    log.get("action", ""),
                    log.get("details", "")[:50] + "..." if len(log.get("details", "")) > 50 else log.get("details", "")
                ])

            t = Table(data, splitByRow=True)
            t.setStyle(TableStyle([
                ('BACKGROUND', (0,0), (-1,0), colors.grey),
                ('TEXTCOLOR', (0,0), (-1,0), colors.whitesmoke),
                ('ALIGN', (0,0), (-1,-1), 'LEFT'),
                ('FONTNAME', (0,0), (-1,0), 'Helvetica-Bold'),
                ('BOTTOMPADDING', (0,0), (-1,0), 12),
                ('BACKGROUND', (0,1), (-1,-1), colors.beige),
                ('GRID', (0,0), (-1,-1), 1, colors.black),
            ]))
            elements.append(t)

        try:
            doc.build(elements)
        except Exception as e:
            logger.error(f"Error generating PDF: {e}")
            raise e
            
        return buffer.getvalue()
