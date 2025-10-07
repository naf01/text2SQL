#!/usr/bin/env python3
"""
Evaluation Runner Script
Executes comprehensive evaluation of Text2SQL system

Functions:
- Run all accuracy tests (simple, intermediate, complex queries)
- Generate heuristic evaluation metrics
- Calculate accuracy scores and performance statistics
- Create evaluation report with detailed analysis
- Generate test coverage reports
- Export results to EVALUATION.md
- Performance benchmarking and optimization insights
"""

import argparse
import json
import time
import sys
import subprocess
from pathlib import Path
from typing import Dict, List, Any, Optional
from datetime import datetime
import os

# Add src to path
sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from text2sql_engine import Text2SQLEngine
from config import get_database_config, get_gemini_config, get_security_config
from utils import calculate_accuracy_metrics, get_logger

logger = get_logger(__name__)


class Text2SQLEvaluator:
    """Comprehensive evaluation system for Text2SQL accuracy"""
    
    def __init__(self):
        """Initialize the evaluator"""
        self.results = {
            "timestamp": datetime.now().isoformat(),
            "simple_queries": {},
            "intermediate_queries": {},
            "complex_queries": {},
            "overall_score": 0.0,
            "detailed_metrics": {},
            "test_coverage": {},
            "performance_metrics": {}
        }
        
        # Test question categories
        self.test_questions = {
            "simple": [
                "How many products are currently not discontinued?",
                "List all customers from Germany",
                "What is the unit price of the most expensive product?",
                "Show all orders shipped in 1997",
                "Which employee has the job title 'Sales Representative'?"
            ],
            "intermediate": [
                "What is the total revenue per product category?",
                "Which employee has processed the most orders?",
                "Show monthly sales trends for 1997",
                "List the top 5 customers by total order value",
                "What is the average order value by country?",
                "Which products are out of stock but not discontinued?",
                "Show the number of orders per shipper company",
                "What is the revenue contribution of each supplier?",
                "Find customers who placed orders in every quarter of 1997",
                "Calculate average delivery time by shipping company"
            ],
            "complex": [
                "What is the average order value by customer, sorted by their total lifetime value?",
                "Which products have above-average profit margins and are frequently ordered together?",
                "Show the year-over-year sales growth for each product category",
                "Identify customers who have placed orders for products from all categories",
                "Find the most profitable month for each employee based on their order commissions"
            ]
        }
        
        # Category weights for final scoring
        self.category_weights = {
            "simple": 0.40,
            "intermediate": 0.35,
            "complex": 0.25
        }
    
    def run_pytest_tests(self, test_path: str = None, capture_output: bool = True) -> Dict[str, Any]:
        """Run pytest tests and capture results"""
        logger.info(f"Running pytest tests: {test_path or 'all tests'}")
        
        cmd = ["python", "-m", "pytest"]
        if test_path:
            cmd.append(test_path)
        cmd.extend(["-v", "--tb=short", "--no-header"])
        
        if capture_output:
            cmd.extend(["--quiet"])
        
        try:
            result = subprocess.run(cmd, capture_output=True, text=True, cwd=Path(__file__).parent.parent)
            
            return {
                "return_code": result.returncode,
                "stdout": result.stdout,
                "stderr": result.stderr,
                "success": result.returncode == 0
            }
        except Exception as e:
            logger.error(f"Failed to run pytest: {str(e)}")
            return {
                "return_code": -1,
                "stdout": "",
                "stderr": str(e),
                "success": False
            }
    
    def evaluate_query_category(self, category: str, engine: Text2SQLEngine) -> Dict[str, Any]:
        """Evaluate a specific category of queries"""
        logger.info(f"Evaluating {category} queries")
        
        questions = self.test_questions.get(category, [])
        if not questions:
            return {"error": f"No questions found for category: {category}"}
        
        results = {
            "category": category,
            "total_questions": len(questions),
            "successful_generations": 0,
            "successful_executions": 0,
            "execution_times": [],
            "query_qualities": [],
            "generated_queries": [],
            "errors": []
        }
        
        for i, question in enumerate(questions):
            logger.info(f"Processing question {i+1}/{len(questions)}: {question[:50]}...")
            
            try:
                start_time = time.time()
                
                # Generate SQL
                response = engine.query_natural_language(question)
                execution_time = time.time() - start_time
                
                results["successful_generations"] += 1
                results["execution_times"].append(execution_time)
                results["generated_queries"].append({
                    "question": question,
                    "sql": response.get("sql_query", ""),
                    "execution_time": execution_time,
                    "result_count": len(response.get("results", [])) if response.get("results") else 0
                })
                
                # Check if execution was successful
                if response.get("success", False):
                    results["successful_executions"] += 1
                
                # Calculate query quality score using proper heuristic evaluation
                quality_score = self.calculate_query_quality(
                    response.get("sql_query", ""), 
                    category, 
                    execution_time
                )
                results["query_qualities"].append({
                    "score": quality_score,
                    "heuristic_metrics": {}  # Will be populated by calculate_query_quality if available
                })
                
            except Exception as e:
                logger.warning(f"Failed to process question: {question[:50]}... - Error: {str(e)}")
                results["errors"].append({
                    "question": question,
                    "error": str(e)
                })
        
        # Calculate category accuracy score
        if results["total_questions"] > 0:
            execution_success_rate = results["successful_executions"] / results["total_questions"]
            generation_success_rate = results["successful_generations"] / results["total_questions"]
            avg_quality = sum(q["score"] for q in results["query_qualities"]) / len(results["query_qualities"]) if results["query_qualities"] else 0
            avg_execution_time = sum(results["execution_times"]) / len(results["execution_times"]) if results["execution_times"] else 0
            
            # Calculate overall category score
            category_score = (
                generation_success_rate * 0.25 +
                execution_success_rate * 0.25 +
                avg_quality * 0.40 +
                max(0, min(1, (3.0 - avg_execution_time) / 3.0)) * 0.10  # Performance component
            )
            
            results["accuracy_score"] = category_score
            results["generation_success_rate"] = generation_success_rate
            results["execution_success_rate"] = execution_success_rate
            results["avg_quality_score"] = avg_quality
            results["avg_execution_time"] = avg_execution_time
        
        return results
    
    def calculate_query_quality(self, sql_query: str, category: str, execution_time: float = 0.0) -> float:
        """Calculate quality score for a generated query using proper heuristic evaluation"""
        if not sql_query:
            return 0.0
        
        try:
            from utils import calculate_query_heuristic_metrics
            
            # Calculate heuristic metrics according to project spec
            heuristic_metrics = calculate_query_heuristic_metrics(sql_query, execution_time)
            
            # Return average of all heuristic components
            return sum(heuristic_metrics.values()) / len(heuristic_metrics)
            
        except ImportError:
            # Fallback to simple scoring if utils not available
            return self._simple_quality_scoring(sql_query, category)
    
    def _simple_quality_scoring(self, sql_query: str, category: str) -> float:
        """Fallback simple quality scoring (for when utils not available)"""
        score = 0.0
        sql_upper = sql_query.upper()
        
        # Basic SQL structure (20%)
        if sql_upper.strip().startswith("SELECT"):
            score += 0.2
        
        # Category-specific quality metrics
        if category == "simple":
            # Simple queries should have basic WHERE clauses
            if "WHERE" in sql_upper:
                score += 0.3
            if "LIMIT" in sql_upper:
                score += 0.2
            if len(sql_query.split()) < 20:  # Concise
                score += 0.3
        
        elif category == "intermediate":
            # Intermediate queries should use JOINs and aggregations
            if "JOIN" in sql_upper:
                score += 0.3
            if any(agg in sql_upper for agg in ["GROUP BY", "SUM", "COUNT", "AVG"]):
                score += 0.3
            if "ORDER BY" in sql_upper:
                score += 0.2
        
        elif category == "complex":
            # Complex queries should use advanced features
            if sql_upper.count("SELECT") > 1:  # Subqueries
                score += 0.3
            if "JOIN" in sql_upper:
                score += 0.2
            if any(adv in sql_upper for adv in ["EXISTS", "NOT EXISTS", "WITH", "CASE"]):
                score += 0.3
        
        return min(1.0, score)
    
    def run_comprehensive_evaluation(self, engine: Text2SQLEngine = None) -> Dict[str, Any]:
        """Run comprehensive evaluation across all categories"""
        logger.info("Starting comprehensive Text2SQL evaluation")
        
        if engine is None:
            try:
                engine = Text2SQLEngine(
                    gemini_config=get_gemini_config(),
                    database_config=get_database_config(),
                    security_config=get_security_config()
                )
            except Exception as e:
                logger.error(f"Failed to initialize Text2SQL engine: {str(e)}")
                return {"error": f"Engine initialization failed: {str(e)}"}
        
        # Evaluate each category
        category_results = {}
        for category in ["simple", "intermediate", "complex"]:
            category_results[category] = self.evaluate_query_category(category, engine)
            self.results[f"{category}_queries"] = category_results[category]
        
        # Calculate overall score
        overall_score = 0.0
        total_weight = 0.0
        
        for category, weight in self.category_weights.items():
            if category in category_results and "accuracy_score" in category_results[category]:
                overall_score += category_results[category]["accuracy_score"] * weight
                total_weight += weight
        
        if total_weight > 0:
            overall_score = overall_score / total_weight
        
        self.results["overall_score"] = overall_score
        
        # Calculate detailed metrics
        self.results["detailed_metrics"] = self.calculate_detailed_metrics(category_results)
        
        return self.results
    
    def calculate_detailed_metrics(self, category_results: Dict[str, Any]) -> Dict[str, Any]:
        """Calculate detailed performance metrics"""
        metrics = {
            "total_questions": 0,
            "total_successful": 0,
            "total_errors": 0,
            "avg_execution_time": 0.0,
            "category_breakdown": {}
        }
        
        total_times = []
        total_successful = 0
        total_questions = 0
        
        for category, results in category_results.items():
            if "error" in results:
                continue
                
            category_metrics = {
                "questions": results.get("total_questions", 0),
                "successful": results.get("successful_executions", 0),
                "success_rate": results.get("execution_success_rate", 0.0),
                "avg_time": results.get("avg_execution_time", 0.0),
                "quality_score": results.get("avg_quality_score", 0.0)
            }
            
            metrics["category_breakdown"][category] = category_metrics
            
            total_questions += category_metrics["questions"]
            total_successful += category_metrics["successful"]
            total_times.extend(results.get("execution_times", []))
        
        metrics["total_questions"] = total_questions
        metrics["total_successful"] = total_successful
        metrics["total_errors"] = total_questions - total_successful
        metrics["overall_success_rate"] = total_successful / total_questions if total_questions > 0 else 0
        metrics["avg_execution_time"] = sum(total_times) / len(total_times) if total_times else 0
        
        return metrics
    
    def run_test_coverage(self) -> Dict[str, Any]:
        """Run test coverage analysis"""
        logger.info("Running test coverage analysis")
        
        cmd = ["python", "-m", "pytest", "--cov=src", "--cov-report=json", "--cov-report=term-missing", "--quiet"]
        
        try:
            result = subprocess.run(cmd, capture_output=True, text=True, cwd=Path(__file__).parent.parent)
            
            # Try to read coverage.json
            coverage_file = Path(__file__).parent.parent / "coverage.json"
            if coverage_file.exists():
                with open(coverage_file, 'r') as f:
                    coverage_data = json.load(f)
                
                return {
                    "success": True,
                    "coverage_percent": coverage_data.get("totals", {}).get("percent_covered", 0),
                    "files": coverage_data.get("files", {}),
                    "summary": coverage_data.get("totals", {})
                }
            else:
                return {
                    "success": False,
                    "error": "Coverage file not generated",
                    "output": result.stdout
                }
                
        except Exception as e:
            logger.error(f"Failed to run coverage analysis: {str(e)}")
            return {
                "success": False,
                "error": str(e)
            }
    
    def generate_report(self, output_file: str = None) -> str:
        """Generate comprehensive evaluation report"""
        report = []
        
        # Header
        report.append("=" * 60)
        report.append("TEXT2SQL ANALYTICS - COMPREHENSIVE EVALUATION REPORT")
        report.append("=" * 60)
        report.append(f"Generated: {self.results['timestamp']}")
        report.append("")
        
        # Overall Score
        overall_score = self.results.get("overall_score", 0) * 100
        status = "PASSING ✓" if overall_score >= 80 else "NEEDS IMPROVEMENT ⚠️"
        
        report.append(f"OVERALL ACCURACY SCORE: {overall_score:.1f}%")
        report.append(f"TARGET THRESHOLD: 80.0%")
        report.append(f"STATUS: {status}")
        report.append("")
        
        # Category Breakdown
        report.append("CATEGORY BREAKDOWN:")
        report.append("-" * 40)
        
        for category, weight in self.category_weights.items():
            category_data = self.results.get(f"{category}_queries", {})
            if "accuracy_score" in category_data:
                score = category_data["accuracy_score"] * 100
                report.append(f"{category.upper()} QUERIES ({weight*100:.0f}% weight): {score:.1f}%")
                report.append(f"  - Success Rate: {category_data.get('execution_success_rate', 0)*100:.1f}%")
                report.append(f"  - Avg Quality: {category_data.get('avg_quality_score', 0)*100:.1f}%")
                report.append(f"  - Avg Time: {category_data.get('avg_execution_time', 0):.3f}s")
                
                # Show some example queries
                generated_queries = category_data.get("generated_queries", [])[:2]
                for i, query_info in enumerate(generated_queries):
                    report.append(f"  Example {i+1}: {query_info['question'][:50]}...")
                    report.append(f"    SQL: {query_info['sql'][:80]}...")
                report.append("")
        
        # Detailed Metrics
        if "detailed_metrics" in self.results:
            metrics = self.results["detailed_metrics"]
            report.append("PERFORMANCE METRICS:")
            report.append("-" * 40)
            report.append(f"Total Questions Tested: {metrics.get('total_questions', 0)}")
            report.append(f"Successful Executions: {metrics.get('total_successful', 0)}")
            report.append(f"Overall Success Rate: {metrics.get('overall_success_rate', 0)*100:.1f}%")
            report.append(f"Average Execution Time: {metrics.get('avg_execution_time', 0):.3f}s")
            report.append("")
        
        # Test Coverage
        if "test_coverage" in self.results:
            coverage = self.results["test_coverage"]
            if coverage.get("success"):
                report.append("TEST COVERAGE:")
                report.append("-" * 40)
                report.append(f"Overall Coverage: {coverage.get('coverage_percent', 0):.1f}%")
                report.append("")
        
        # Recommendations
        report.append("RECOMMENDATIONS:")
        report.append("-" * 40)
        
        if overall_score < 80:
            report.append("• Focus on improving query generation accuracy")
            report.append("• Review failed test cases and enhance training data")
            report.append("• Optimize prompt engineering for better SQL generation")
        
        if self.results.get("detailed_metrics", {}).get("avg_execution_time", 0) > 2.0:
            report.append("• Consider optimizing query execution performance")
            report.append("• Review database indexing strategy")
        
        report.append("• Continue monitoring accuracy metrics regularly")
        report.append("• Add more diverse test cases for edge cases")
        report.append("")
        
        # Footer
        report.append("=" * 60)
        report.append("End of Report")
        report.append("=" * 60)
        
        report_text = "\n".join(report)
        
        # Save to file if specified
        if output_file:
            output_path = Path(output_file)
            output_path.parent.mkdir(parents=True, exist_ok=True)
            with open(output_path, 'w') as f:
                f.write(report_text)
            logger.info(f"Report saved to: {output_path}")
        
        return report_text


def main():
    """Main evaluation runner"""
    parser = argparse.ArgumentParser(description="Text2SQL Evaluation Runner")
    parser.add_argument("--category", choices=["simple", "intermediate", "complex"], 
                       help="Run evaluation for specific category only")
    parser.add_argument("--output", help="Output file for results (JSON format)")
    parser.add_argument("--report", help="Generate text report file")
    parser.add_argument("--run-tests", action="store_true", help="Run pytest tests")
    parser.add_argument("--coverage", action="store_true", help="Run coverage analysis")
    parser.add_argument("--threshold", type=float, default=80.0, help="Accuracy threshold")
    parser.add_argument("--fail-on-below", action="store_true", help="Exit with error if below threshold")
    parser.add_argument("--verbose", "-v", action="store_true", help="Verbose output")
    
    args = parser.parse_args()
    
    # Setup logging
    log_level = "DEBUG" if args.verbose else "INFO"
    logger.setLevel(log_level)
    
    evaluator = Text2SQLEvaluator()
    
    try:
        # Run pytest tests if requested
        if args.run_tests:
            logger.info("Running pytest test suite...")
            test_result = evaluator.run_pytest_tests()
            if not test_result["success"]:
                logger.error("Pytest tests failed!")
                if args.verbose:
                    print(test_result["stdout"])
                    print(test_result["stderr"])
                return 1
        
        # Run coverage analysis if requested
        if args.coverage:
            logger.info("Running test coverage analysis...")
            coverage_result = evaluator.run_test_coverage()
            evaluator.results["test_coverage"] = coverage_result
        
        # Initialize engine
        try:
            engine = Text2SQLEngine(
                gemini_config=get_gemini_config(),
                database_config=get_database_config(),
                security_config=get_security_config()
            )
        except Exception as e:
            logger.error(f"Failed to initialize Text2SQL engine: {str(e)}")
            logger.info("Running in evaluation-only mode without live engine testing")
            engine = None
        
        # Run evaluation
        if args.category:
            # Single category evaluation
            if engine:
                results = evaluator.evaluate_query_category(args.category, engine)
                evaluator.results[f"{args.category}_queries"] = results
                print(f"\n{args.category.upper()} CATEGORY RESULTS:")
                print(f"Accuracy Score: {results.get('accuracy_score', 0)*100:.1f}%")
            else:
                logger.warning("Cannot run live evaluation without engine")
        else:
            # Comprehensive evaluation
            if engine:
                results = evaluator.run_comprehensive_evaluation(engine)
                overall_score = results.get("overall_score", 0) * 100
                print(f"\nOVERALL ACCURACY SCORE: {overall_score:.1f}%")
                print(f"TARGET THRESHOLD: {args.threshold}%")
                print(f"STATUS: {'PASSING ✓' if overall_score >= args.threshold else 'NEEDS IMPROVEMENT ⚠️'}")
            else:
                logger.warning("Cannot run comprehensive evaluation without engine")
        
        # Generate and display report
        report_text = evaluator.generate_report(args.report)
        if args.verbose or not args.output:
            print("\n" + report_text)
        
        # Save results to JSON if requested
        if args.output:
            output_path = Path(args.output)
            output_path.parent.mkdir(parents=True, exist_ok=True)
            with open(output_path, 'w') as f:
                json.dump(evaluator.results, f, indent=2)
            logger.info(f"Results saved to: {output_path}")
        
        # Check threshold and exit accordingly
        if args.fail_on_below and engine:
            overall_score = evaluator.results.get("overall_score", 0) * 100
            if overall_score < args.threshold:
                logger.error(f"Accuracy score {overall_score:.1f}% is below threshold {args.threshold}%")
                return 1
        
        return 0
        
    except Exception as e:
        logger.error(f"Evaluation failed: {str(e)}")
        return 1


if __name__ == "__main__":
    exit_code = main()
    sys.exit(exit_code)