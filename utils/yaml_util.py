import yaml
import os

class YamlUtil:
    @staticmethod
    def read_yaml(file_path):
        """
        读取yaml文件，返回字典/列表格式
        :param file_path: 相对于项目根目录的文件路径，如 config/config.yaml
        """
        # 拼接绝对路径，解决执行路径不一致的问题
        abs_path = os.path.join(os.path.dirname(__file__), "..", file_path)
        with open(abs_path, "r", encoding="utf-8") as f:
            return yaml.safe_load(f)
