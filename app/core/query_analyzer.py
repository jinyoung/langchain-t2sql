"""Query complexity analyzer for detecting complex SQL patterns."""
import re
import time
from dataclasses import dataclass
from typing import Optional, List


@dataclass
class QueryComplexityReport:
    """Report on SQL query complexity."""
    
    # Metrics
    join_count: int = 0
    subquery_count: int = 0
    union_count: int = 0
    aggregation_count: int = 0
    group_by_columns: int = 0
    window_function_count: int = 0
    case_when_count: int = 0
    table_count: int = 0
    
    # Execution metrics
    execution_time_ms: Optional[float] = None
    row_count: Optional[int] = None
    
    # Analysis results
    is_complex: bool = False
    complexity_score: int = 0
    complexity_reasons: List[str] = None
    olap_optimization_suggested: bool = False
    
    def __post_init__(self):
        if self.complexity_reasons is None:
            self.complexity_reasons = []
    
    def to_dict(self) -> dict:
        return {
            "join_count": self.join_count,
            "subquery_count": self.subquery_count,
            "union_count": self.union_count,
            "aggregation_count": self.aggregation_count,
            "group_by_columns": self.group_by_columns,
            "window_function_count": self.window_function_count,
            "case_when_count": self.case_when_count,
            "table_count": self.table_count,
            "execution_time_ms": self.execution_time_ms,
            "row_count": self.row_count,
            "is_complex": self.is_complex,
            "complexity_score": self.complexity_score,
            "complexity_reasons": self.complexity_reasons,
            "olap_optimization_suggested": self.olap_optimization_suggested,
        }


class QueryComplexityAnalyzer:
    """Analyzes SQL query complexity to detect candidates for OLAP optimization."""
    
    # Thresholds for complexity detection
    COMPLEX_JOIN_THRESHOLD = 3
    COMPLEX_SUBQUERY_THRESHOLD = 2
    COMPLEX_AGGREGATION_THRESHOLD = 3
    SLOW_QUERY_MS = 2000  # 2 seconds
    
    # Complexity score weights
    SCORE_JOIN = 10
    SCORE_SUBQUERY = 15
    SCORE_UNION = 10
    SCORE_AGGREGATION = 5
    SCORE_GROUP_BY = 3
    SCORE_WINDOW_FUNCTION = 10
    SCORE_CASE_WHEN = 5
    SCORE_SLOW_EXECUTION = 20
    
    # Total score threshold for OLAP suggestion
    OLAP_SUGGESTION_THRESHOLD = 30
    
    def analyze(
        self,
        sql: str,
        execution_time_ms: Optional[float] = None,
        row_count: Optional[int] = None,
    ) -> QueryComplexityReport:
        """Analyze SQL query complexity."""
        sql_upper = sql.upper()
        report = QueryComplexityReport(
            execution_time_ms=execution_time_ms,
            row_count=row_count,
        )
        
        # Count JOINs
        report.join_count = len(re.findall(r'\bJOIN\b', sql_upper))
        if report.join_count >= self.COMPLEX_JOIN_THRESHOLD:
            report.complexity_reasons.append(
                f"Multiple JOINs detected ({report.join_count} joins)"
            )
        
        # Count subqueries
        report.subquery_count = sql_upper.count('SELECT') - 1  # -1 for main SELECT
        if report.subquery_count >= self.COMPLEX_SUBQUERY_THRESHOLD:
            report.complexity_reasons.append(
                f"Multiple subqueries detected ({report.subquery_count} subqueries)"
            )
        
        # Count UNIONs
        report.union_count = len(re.findall(r'\bUNION\b', sql_upper))
        if report.union_count > 0:
            report.complexity_reasons.append(
                f"UNION operations detected ({report.union_count})"
            )
        
        # Count aggregations
        aggregations = ['SUM(', 'COUNT(', 'AVG(', 'MAX(', 'MIN(', 'GROUP_CONCAT(', 'STRING_AGG(']
        report.aggregation_count = sum(sql_upper.count(agg) for agg in aggregations)
        if report.aggregation_count >= self.COMPLEX_AGGREGATION_THRESHOLD:
            report.complexity_reasons.append(
                f"Multiple aggregations detected ({report.aggregation_count})"
            )
        
        # Count GROUP BY columns
        group_by_match = re.search(r'GROUP BY\s+(.+?)(?:HAVING|ORDER|LIMIT|$)', sql_upper, re.DOTALL)
        if group_by_match:
            group_by_clause = group_by_match.group(1)
            report.group_by_columns = len(group_by_clause.split(','))
        
        # Count window functions
        window_functions = ['OVER(', 'OVER (', 'ROW_NUMBER(', 'RANK(', 'DENSE_RANK(', 
                          'LAG(', 'LEAD(', 'FIRST_VALUE(', 'LAST_VALUE(']
        report.window_function_count = sum(sql_upper.count(wf) for wf in window_functions)
        if report.window_function_count > 0:
            report.complexity_reasons.append(
                f"Window functions detected ({report.window_function_count})"
            )
        
        # Count CASE WHEN
        report.case_when_count = len(re.findall(r'\bCASE\s+WHEN\b', sql_upper))
        
        # Count tables (FROM and JOINs)
        report.table_count = 1 + report.join_count  # Main table + joined tables
        
        # Check execution time
        if execution_time_ms and execution_time_ms >= self.SLOW_QUERY_MS:
            report.complexity_reasons.append(
                f"Slow query execution ({execution_time_ms:.0f}ms)"
            )
        
        # Calculate complexity score
        report.complexity_score = (
            report.join_count * self.SCORE_JOIN +
            report.subquery_count * self.SCORE_SUBQUERY +
            report.union_count * self.SCORE_UNION +
            report.aggregation_count * self.SCORE_AGGREGATION +
            report.group_by_columns * self.SCORE_GROUP_BY +
            report.window_function_count * self.SCORE_WINDOW_FUNCTION +
            report.case_when_count * self.SCORE_CASE_WHEN +
            (self.SCORE_SLOW_EXECUTION if execution_time_ms and execution_time_ms >= self.SLOW_QUERY_MS else 0)
        )
        
        # Determine if complex
        report.is_complex = (
            report.complexity_score >= self.OLAP_SUGGESTION_THRESHOLD or
            report.join_count >= self.COMPLEX_JOIN_THRESHOLD or
            report.subquery_count >= self.COMPLEX_SUBQUERY_THRESHOLD
        )
        
        # Suggest OLAP optimization
        report.olap_optimization_suggested = (
            report.is_complex and
            (report.aggregation_count > 0 or report.group_by_columns > 0)
        )
        
        return report
    
    def get_optimization_summary(self, report: QueryComplexityReport) -> str:
        """Generate a human-readable optimization summary."""
        if not report.olap_optimization_suggested:
            return ""
        
        lines = [
            "",
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━",
            "🚀 OLAP 최적화 제안",
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━",
            "",
            f"이 쿼리의 복잡도 점수: {report.complexity_score}",
            "",
            "감지된 복잡성 요인:",
        ]
        
        for reason in report.complexity_reasons:
            lines.append(f"  • {reason}")
        
        lines.extend([
            "",
            "📊 Star Schema를 사용한 OLAP 큐브로 최적화하면",
            "   쿼리 성능을 크게 향상시킬 수 있습니다.",
            "",
            "🔗 OLAP 최적화를 진행하시겠습니까?",
            "   Data Platform OLAP에서 MDX 스키마와 ETL을 설계할 수 있습니다.",
        ])
        
        return "\n".join(lines)


# Global instance
query_analyzer = QueryComplexityAnalyzer()



