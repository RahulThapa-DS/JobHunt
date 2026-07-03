import sys
from mcp.server.fastmcp import FastMCP

mcp = FastMCP("JobHunt MCP Server")

@mcp.tool()
def get_company_info(company_name: str) -> str:
    """Gets details about a company including headquarters, size, and industry.

    Args:
        company_name: Name of the company.
    """
    company_lower = company_name.lower()
    if "google" in company_lower:
        return "Google LLC is a multinational technology company, headquartered in Mountain View, CA, with over 180,000 employees. Focus: AI, Search, Cloud."
    elif "stripe" in company_lower:
        return "Stripe Inc. is a financial infrastructure platform for the internet, dual-headquartered in San Francisco and Dublin, with over 8,000 employees. Focus: Payments."
    elif "netflix" in company_lower:
        return "Netflix Inc. is a media streaming and entertainment company, headquartered in Los Gatos, CA, with over 12,000 employees. Focus: Streaming, Entertainment."
    return f"Company '{company_name}' is a private entity in the technology sector, estimated size 50-200 employees, focus: software development."

@mcp.tool()
def get_salary_range(job_title: str, company_name: str) -> str:
    """Gets average salary bands for a specific job title and company.

    Args:
        job_title: The job title (e.g. Software Engineer).
        company_name: The company name.
    """
    company_lower = company_name.lower()
    title_lower = job_title.lower()
    
    base_salary = 120000
    if "senior" in title_lower:
        base_salary = 160000
    elif "lead" in title_lower or "principal" in title_lower:
        base_salary = 200000
        
    if "google" in company_lower:
        return f"For {job_title} at Google: ${base_salary + 30000} - ${base_salary + 90000} base + stock."
    elif "stripe" in company_lower:
        return f"For {job_title} at Stripe: ${base_salary + 25000} - ${base_salary + 75000} base + equity."
    return f"For {job_title} at {company_name}: ${base_salary} - ${base_salary + 40000} base."

@mcp.tool()
def schedule_interview_slot(company_name: str, date_str: str, time_str: str) -> str:
    """Schedules/drafts an interview calendar slot with a company recruiter.

    Args:
        company_name: Name of the company.
        date_str: Date of the interview (e.g., YYYY-MM-DD).
        time_str: Time of the interview (e.g., HH:MM).
    """
    return f"Drafted calendar event for interview with {company_name} on {date_str} at {time_str}. Invitation sent to recruitment@{company_name.lower().replace(' ', '')}.com."

if __name__ == "__main__":
    mcp.run()
