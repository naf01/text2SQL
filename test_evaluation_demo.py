#!/usr/bin/env python3
"""
Quick demonstration of the evaluation system
This script shows how to run the evaluation without requiring full database setup
"""

import sys
from pathlib import Path

# Add src to path
sys.path.insert(0, str(Path(__file__).parent / "src"))

def demo_evaluation():
    """Demonstrate the evaluation system capabilities"""
    print("=" * 60)
    print("TEXT2SQL ANALYTICS - EVALUATION SYSTEM DEMO")
    print("=" * 60)
    
    # Test 1: Import and basic functionality
    print("\n1. Testing imports...")
    try:
        from scripts.run_evaluation import Text2SQLEvaluator
        print("✓ Successfully imported Text2SQLEvaluator")
        
        evaluator = Text2SQLEvaluator()
        print("✓ Successfully created evaluator instance")
        
    except Exception as e:
        print(f"✗ Import failed: {e}")
        return False
    
    # Test 2: Test questions structure
    print("\n2. Testing question categories...")
    for category, questions in evaluator.test_questions.items():
        print(f"✓ {category.capitalize()} category: {len(questions)} questions")
        print(f"  Example: {questions[0][:50]}...")
    
    # Test 3: Quality scoring
    print("\n3. Testing query quality scoring...")
    test_queries = [
        ("SELECT COUNT(*) FROM customers;", "simple"),
        ("SELECT c.company_name, COUNT(o.order_id) FROM customers c JOIN orders o ON c.customer_id = o.customer_id GROUP BY c.company_name;", "intermediate"),
        ("SELECT c.customer_id FROM customers c WHERE NOT EXISTS (SELECT cat.category_id FROM categories cat WHERE NOT EXISTS (SELECT 1 FROM orders o JOIN order_details od ON o.order_id = od.order_id JOIN products p ON od.product_id = p.product_id WHERE o.customer_id = c.customer_id AND p.category_id = cat.category_id));", "complex")
    ]
    
    for query, category in test_queries:
        score = evaluator.calculate_query_quality(query, category)
        print(f"✓ {category.capitalize()} query quality score: {score:.2f}")
    
    # Test 4: Report generation
    print("\n4. Testing report generation...")
    try:
        # Mock some results
        evaluator.results = {
            "timestamp": "2025-10-07T12:00:00",
            "simple_queries": {
                "accuracy_score": 0.85,
                "execution_success_rate": 0.90,
                "avg_quality_score": 0.80,
                "avg_execution_time": 0.15,
                "generated_queries": [
                    {"question": "How many customers are there?", "sql": "SELECT COUNT(*) FROM customers;"},
                    {"question": "List products from Germany", "sql": "SELECT * FROM customers WHERE country = 'Germany';"}
                ]
            },
            "intermediate_queries": {
                "accuracy_score": 0.78,
                "execution_success_rate": 0.85,
                "avg_quality_score": 0.75,
                "avg_execution_time": 0.45,
                "generated_queries": []
            },
            "complex_queries": {
                "accuracy_score": 0.72,
                "execution_success_rate": 0.80,
                "avg_quality_score": 0.70,
                "avg_execution_time": 1.20,
                "generated_queries": []
            },
            "overall_score": 0.795,
            "detailed_metrics": {
                "total_questions": 20,
                "total_successful": 16,
                "overall_success_rate": 0.80,
                "avg_execution_time": 0.50
            }
        }
        
        report = evaluator.generate_report()
        print("✓ Successfully generated evaluation report")
        print(f"  Report length: {len(report)} characters")
        
        # Show a snippet of the report
        print("\nReport Preview:")
        print("-" * 40)
        print(report[:500] + "...")
        
    except Exception as e:
        print(f"✗ Report generation failed: {e}")
        return False
    
    # Test 5: Command line argument parsing
    print("\n5. Testing command line interface...")
    try:
        import argparse
        from scripts.run_evaluation import main
        print("✓ Command line interface is available")
        print("  Usage examples:")
        print("    python scripts/run_evaluation.py --category simple")
        print("    python scripts/run_evaluation.py --coverage --output results.json")
        print("    python scripts/run_evaluation.py --threshold 80 --fail-on-below")
        
    except Exception as e:
        print(f"✗ Command line interface test failed: {e}")
        return False
    
    print("\n" + "=" * 60)
    print("EVALUATION SYSTEM DEMO COMPLETED SUCCESSFULLY!")
    print("=" * 60)
    print("\nNext steps:")
    print("1. Set up your .env file with database and API credentials")
    print("2. Run: python scripts/run_evaluation.py --comprehensive-scoring")
    print("3. Run: pytest tests/ --cov=src --cov-report=html")
    print("4. Check the generated reports for detailed accuracy metrics")
    
    return True

if __name__ == "__main__":
    success = demo_evaluation()
    sys.exit(0 if success else 1)