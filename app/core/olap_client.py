"""Client for data-platform-olap API integration."""
import httpx
from typing import Optional, Dict, Any
from dataclasses import dataclass

from app.config import settings


@dataclass
class OLAPSuggestion:
    """OLAP optimization suggestion from data-platform-olap."""
    cube_name: Optional[str] = None
    fact_table: Optional[str] = None
    dimensions: list = None
    measures: list = None
    etl_strategy: Optional[str] = None
    frontend_url: Optional[str] = None
    error: Optional[str] = None
    
    def __post_init__(self):
        if self.dimensions is None:
            self.dimensions = []
        if self.measures is None:
            self.measures = []


class OLAPClient:
    """Client for communicating with data-platform-olap service."""
    
    def __init__(self, base_url: str = None):
        self.base_url = base_url or settings.olap_service_url
        self.frontend_url = settings.olap_frontend_url
    
    async def suggest_optimization(
        self,
        sql: str,
        question: str,
        complexity_report: Dict[str, Any],
    ) -> OLAPSuggestion:
        """Send query info to OLAP service and get optimization suggestions.
        
        Args:
            sql: The complex SQL query
            question: The original natural language question
            complexity_report: Query complexity analysis report
            
        Returns:
            OLAPSuggestion with cube design suggestions and frontend URL
        """
        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                # Call the ETL suggest endpoint
                response = await client.post(
                    f"{self.base_url}/api/etl/suggest",
                    json={
                        "cube_description": self._build_cube_description(
                            sql, question, complexity_report
                        ),
                        # These could come from context if available
                        "user_id": None,
                        "project_name": None,
                    }
                )
                
                if response.status_code != 200:
                    return OLAPSuggestion(
                        error=f"OLAP service error: {response.status_code}"
                    )
                
                result = response.json()
                suggestion = result.get("suggestion", {})
                
                return OLAPSuggestion(
                    cube_name=suggestion.get("cube_name"),
                    fact_table=suggestion.get("fact_table"),
                    dimensions=suggestion.get("dimensions", []),
                    measures=suggestion.get("measures", []),
                    etl_strategy=suggestion.get("etl_strategy"),
                    frontend_url=self._build_frontend_url(sql, question),
                )
                
        except httpx.ConnectError:
            # OLAP service not available - provide link anyway
            return OLAPSuggestion(
                frontend_url=self._build_frontend_url(sql, question),
                error="OLAP service not available, but you can access it directly"
            )
        except Exception as e:
            return OLAPSuggestion(
                frontend_url=self._build_frontend_url(sql, question),
                error=str(e)
            )
    
    def _build_cube_description(
        self,
        sql: str,
        question: str,
        complexity_report: Dict[str, Any],
    ) -> str:
        """Build a description for the OLAP service."""
        lines = [
            f"사용자 질문: {question}",
            "",
            "복잡한 SQL 쿼리가 감지되었습니다:",
            f"- JOIN 수: {complexity_report.get('join_count', 0)}",
            f"- 서브쿼리 수: {complexity_report.get('subquery_count', 0)}",
            f"- 집계 함수 수: {complexity_report.get('aggregation_count', 0)}",
            f"- GROUP BY 컬럼 수: {complexity_report.get('group_by_columns', 0)}",
            "",
            "원본 SQL:",
            sql[:500],  # Limit SQL length
            "",
            "이 쿼리를 최적화할 Star Schema 큐브를 제안해주세요.",
        ]
        return "\n".join(lines)
    
    def _build_frontend_url(self, sql: str, question: str) -> str:
        """Build the frontend URL with query parameters."""
        import urllib.parse
        
        # Encode the SQL and question for URL
        params = {
            "mode": "optimize",
            "from": "text2sql",
            "q": question[:200] if question else "",
        }
        
        query_string = urllib.parse.urlencode(params)
        return f"{self.frontend_url}?{query_string}"
    
    async def check_health(self) -> bool:
        """Check if OLAP service is available."""
        try:
            async with httpx.AsyncClient(timeout=5.0) as client:
                response = await client.get(f"{self.base_url}/api/health")
                return response.status_code == 200
        except Exception:
            return False
    
    def get_olap_link_message(
        self,
        suggestion: OLAPSuggestion,
        complexity_report: Dict[str, Any],
    ) -> str:
        """Generate a message with OLAP optimization link."""
        lines = [
            "",
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━",
            "📊 OLAP 최적화 제안",
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━",
            "",
            f"복잡도 점수: {complexity_report.get('complexity_score', 0)}",
            "",
            "감지된 복잡성 요인:",
        ]
        
        for reason in complexity_report.get("complexity_reasons", []):
            lines.append(f"  • {reason}")
        
        lines.extend([
            "",
            "Star Schema 기반 OLAP 큐브로 최적화하면",
            "쿼리 성능을 크게 향상시킬 수 있습니다.",
        ])
        
        if suggestion.cube_name:
            lines.extend([
                "",
                "제안된 큐브 구조:",
                f"  • 큐브 이름: {suggestion.cube_name}",
                f"  • 팩트 테이블: {suggestion.fact_table}",
            ])
            if suggestion.dimensions:
                lines.append(f"  • 차원: {', '.join(suggestion.dimensions)}")
            if suggestion.measures:
                lines.append(f"  • 측정값: {', '.join(suggestion.measures)}")
        
        lines.extend([
            "",
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━",
            f"🔗 OLAP 최적화 바로가기: {suggestion.frontend_url}",
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━",
        ])
        
        return "\n".join(lines)


# Global instance
olap_client = OLAPClient()



