"""
Setup configuration for Text2SQL Analytics System
Package installation and configuration
"""

from setuptools import setup, find_packages
from pathlib import Path

# Read README
this_directory = Path(__file__).parent
long_description = (this_directory / "README.md").read_text(encoding='utf-8')

# Read requirements
requirements = []
requirements_path = this_directory / "requirements.txt"
if requirements_path.exists():
    with open(requirements_path, 'r', encoding='utf-8') as f:
        requirements = [
            line.strip() 
            for line in f.readlines() 
            if line.strip() and not line.startswith('#')
        ]

setup(
    name="text2sql-analytics",
    version="1.0.0",
    author="Backend Engineer Assessment",
    author_email="nazmussakib3575@gmail.com",
    description="Production-ready Text2SQL analytics system with PostgreSQL and Google Gemini API",
    long_description=long_description,
    long_description_content_type="text/markdown",
    url="https://github.com/your-username/text2sql-analytics",
    packages=find_packages(where="src"),
    package_dir={"": "src"},
    classifiers=[
        "Development Status :: 4 - Beta",
        "Intended Audience :: Developers",
        "Topic :: Database",
        "Topic :: Scientific/Engineering :: Artificial Intelligence",
        "License :: OSI Approved :: MIT License",
        "Programming Language :: Python :: 3",
        "Programming Language :: Python :: 3.10",
        "Programming Language :: Python :: 3.11",
        "Programming Language :: Python :: 3.12",
    ],
    python_requires=">=3.10",
    install_requires=requirements,
    extras_require={
        "dev": [
            "pytest>=7.4.0",
            "pytest-cov>=4.1.0",
            "pytest-asyncio>=0.21.0",
            "black>=23.0.0",
            "flake8>=6.0.0",
            "mypy>=1.6.0",
        ],
        "api": [
            "fastapi>=0.104.0",
            "uvicorn>=0.24.0",
        ],
    },
    entry_points={
        "console_scripts": [
            "text2sql-setup=scripts.setup_database:main",
            "text2sql-eval=scripts.run_evaluation:main",
        ],
    },
    include_package_data=True,
    package_data={
        "": ["data/schema/*.sql", "data/raw/*.xlsx"],
    },
    project_urls={
        "Bug Reports": "https://github.com/your-username/text2sql-analytics/issues",
        "Source": "https://github.com/your-username/text2sql-analytics",
        "Documentation": "https://github.com/your-username/text2sql-analytics#readme",
    },
)