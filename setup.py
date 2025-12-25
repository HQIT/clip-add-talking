from setuptools import setup, find_packages

setup(
    name="clip-add-talking",
    version="0.1.0",
    description="给视频片段添加讲话人画中画",
    packages=find_packages(),
    python_requires=">=3.8",
    entry_points={
        "console_scripts": [
            "clip-add-talking=clip_add_talking.cli:main",
        ],
    },
)

