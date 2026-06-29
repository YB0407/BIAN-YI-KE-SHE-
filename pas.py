import re
import sys
from datetime import datetime

class Compiler:
    def __init__(self):
        self.tokens = []# 词法分析结果
        self.pos = 0# 当前词法分析位置
        self.quads = []# 四元组序列
        self.quad_count = 0#四元组数量
        self.temp_count = 0#临时变量编号
        self.label_count = 100#四元组编号

    # --- 1. 词法分析 (Lexer) ---
    def tokenize(self, code):
        patterns = [ 
            ('WHILE', r'\bwhile\b'),
            ('DO', r'\bdo\b'),
            ('IF', r'\bif\b'),
            ('THEN', r'\bthen\b'),
            ('ELSE', r'\belse\b'),
            ('BEGIN', r'\bbegin\b'),
            ('END', r'\bend\b'),
            ('AND', r'\band\b'),
            ('OR', r'\bor\b'),
            ('NOT', r'\bnot\b'),
            ('ASSIGN', r':='),
            ('NE', r'<>'),
            ('GE', r'>='),
            ('LE', r'<='),
            ('GT', r'>'),
            ('LT', r'<'),
            ('EQ', r'='),
            ('PLUS', r'\+'),
            ('MINUS', r'-'),
            ('MULT', r'\*'),
            ('DIV', r'/'),
            ('LPAREN', r'\('),
            ('RPAREN', r'\)'),
            ('SEMICOLON', r';'),
            ('ID', r'[a-zA-Z_][a-zA-Z0-9_]*'),
            ('NUM', r'\d+'),
            ('SKIP', r'[ \t\n\r]+'),
            ('MISMATCH', r'.')
        ]
        
        token_regex = '|'.join(f'(?P<{name}>{pattern})' for name, pattern in patterns)# 正则表达式模式
        
        for match in re.finditer(token_regex, code):
            kind = match.lastgroup #获取类型
            value = match.group() # 获取值
            if kind == 'SKIP':# 跳过空白符
                continue
            if kind == 'MISMATCH':
                raise SyntaxError(f"Unexpected character: {value}") #未知字符错误
            self.tokens.append((kind, value))# 词法分析结果tokens序列


    def full_tokenize(self, code):
        self.tokenize(code)

    # --- 2. 辅助函数 ---
    def current_token(self):# 获取当前token
        if self.pos < len(self.tokens):
            return self.tokens[self.pos]
        return ('EOF', None)

    def consume(self, expected_kind=None):# 语法分析时消耗token
        token = self.current_token()
        if expected_kind and token[0] != expected_kind:
            raise SyntaxError(f"Expected {expected_kind}, got {token}")# 语法错误
        self.pos += 1
        return token

    def new_temp(self):# 生成T1,T2...
        self.temp_count += 1
        return f"T{self.temp_count}"

    def emit(self, op, arg1, arg2, result):# 生成四元组
        quad = f"{self.label_count} ({op}, {arg1}, {arg2}, {result})"
        self.quads.append(quad)
        self.label_count += 1
        return len(self.quads) - 1

    def emit_empty(self):
        """生成一个空行（用于表示程序结束）"""
        quad = f"{self.label_count}"
        self.quads.append(quad)
        self.label_count += 1
        return len(self.quads) - 1

    def backpatch(self, index, target_label):
        """回填跳转地址"""
        if index < 0 or index >= len(self.quads):
            return
        
        old_quad = self.quads[index]
        parts = old_quad.split(', ')
        if len(parts) >= 4:
            last_part = parts[-1]
            if last_part.endswith(')'):
                last_part = last_part[:-1]
            parts[-1] = f"{target_label})"
            self.quads[index] = ', '.join(parts)

    # --- 3. 语法分析与翻译 ---
    
    #运算表达式层left op right：加减-》乘除-》因子
    def parse_expr(self): #解析运算表达式
        left = self.parse_term()#递归至乘除层，返回结果作为左操作数
        while self.current_token()[0] in ['PLUS', 'MINUS']:#表达式最底层，加减
            op_token = self.consume()
            op = op_token[1]
            right = self.parse_term()#递归解析，返回结果作为右操作数
            
            temp = self.new_temp()
            self.emit(op, left, right, temp)
            left = temp
            
        return left
    
    def parse_term(self): #乘除
        left = self.parse_factor()#递归表达式最高层，因子层
        
        while self.current_token()[0] in ['MULT', 'DIV']:
            op_token = self.consume()
            op = op_token[1]
            right = self.parse_factor()
            
            temp = self.new_temp()
            self.emit(op, left, right, temp)
            left = temp
            
        return left

    def parse_factor(self):
        token = self.current_token()
        
        if token[0] == 'NUM' or token[0] == 'ID':#因子层，提取数字或标识符直接返回
            self.consume()
            return token[1]
        elif token[0] == 'LPAREN':#因子层，处理括号表达式，递归解析（）中的运算表达式
            self.consume()
            val = self.parse_expr()
            self.consume('RPAREN')
            return val
        else:
            raise SyntaxError(f"Expected factor, got {token}") #运算使用变量名或数字以外的

   
   
   
   
   
   
   
   
    def parse_condition(self):
        """解析布尔表达式，支持 AND, OR, NOT, <, <=, <>, >, >=, =
        返回 (true_list, false_list)：需要回填的跳转索引列表
        """
        return self._parse_bool_or()


    def _parse_bool_or(self):
        """处理 OR 运算（最低优先级）
        短路：前面条件为假才需要继续检查下一个条件
        """
        true_list, false_list = self._parse_bool_and()
        
        while self.current_token()[0] == 'OR':
            self.consume('OR')
            # 回填前一个条件的 false 跳转：跳到下一个条件检查
            next_check = self.label_count
            for idx in false_list:
                self.backpatch(idx, next_check)
            right_true, right_false = self._parse_bool_and()
            true_list.extend(right_true)
            false_list = right_false
            
        return true_list, false_list

    def _parse_bool_and(self):
        """处理 AND 运算
        短路：前面条件为真才需要继续检查下一个条件
        """
        true_list, false_list = self._parse_bool_not()
        
        while self.current_token()[0] == 'AND':
            self.consume('AND')
            # 回填前一个条件的 true 跳转：跳到下一个条件检查
            next_check = self.label_count
            for idx in true_list:
                self.backpatch(idx, next_check)
            right_true, right_false = self._parse_bool_not()
            false_list.extend(right_false)
            true_list = right_true
            
        return true_list, false_list

    def _parse_bool_not(self):
        """处理 NOT 运算"""
        negated = False
        while self.current_token()[0] == 'NOT':
            self.consume('NOT')
            negated = not negated
        
        true_list, false_list = self._parse_relational()
        
        if negated:
            return false_list, true_list
        
        return true_list, false_list

    def _parse_relational(self):
        """解析单个关系表达式，返回 (true_list, false_list)"""
        if self.current_token()[0] == 'LPAREN':
            self.consume('LPAREN')
            true_list, false_list = self.parse_condition()
            self.consume('RPAREN')
            return true_list, false_list
        
        left = self.parse_expr()
        op_token = self.current_token()
        if op_token[0] not in ['GT', 'GE', 'EQ', 'LT', 'LE', 'NE']:
            raise SyntaxError(f"Expected comparison operator, got {op_token}")
        self.consume()
        op = op_token[0]
        right = self.parse_expr()
        
        jmp_op_map = {'GT': 'j>', 'GE': 'j>=', 'EQ': 'j=', 'LT': 'j<', 'LE': 'j<=', 'NE': 'j<>'}
        jump_op = jmp_op_map[op]
        
        true_idx = self.emit(jump_op, left, right, "?")
        false_idx = self.emit('j', '', '', "?")
        
        return [true_idx], [false_idx]

    def parse_statement(self):
        token = self.current_token()
        
        # 1. WHILE 循环
        if token[0] == 'WHILE':
            self.consume('WHILE')
            
            # 记录循环开始标签（用于回跳）
            loop_start = self.label_count
            
            # 解析条件（parse_condition 内部生成所有条件跳转四元式）
            true_list, false_list = self.parse_condition()
            
            # 检查 DO
            if self.current_token()[0] != 'DO':
                raise SyntaxError("Expected 'DO' after condition")
            self.consume('DO')
            
            # 记录循环体开始标签
            body_start = self.label_count
            
            # 解析循环体
            self.parse_statement()
            
            # 循环体结束后跳转回循环开始
            self.emit('j', '', '', loop_start)
            
            # 回填跳转：条件为真 → 进入循环体
            for idx in true_list:
                self.backpatch(idx, body_start)
            # 回填跳转：条件为假 → 跳出循环
            for idx in false_list:
                self.backpatch(idx, self.label_count)

        # 2. BEGIN...END 块
        elif token[0] == 'BEGIN':
            self.consume('BEGIN')
            while self.current_token()[0] != 'END' and self.current_token()[0] != 'EOF':
                self.parse_statement()
                if self.current_token()[0] == 'SEMICOLON':
                    self.consume('SEMICOLON')
            if self.current_token()[0] == 'END':
                self.consume('END')

        # 3. IF...THEN...ELSE
        elif token[0] == 'IF':
            self.consume('IF')
            
            # 解析条件（parse_condition 内部生成所有条件跳转四元式）
            true_list, false_list = self.parse_condition()
            
            # 检查 THEN
            if self.current_token()[0] != 'THEN':
                raise SyntaxError("Expected 'THEN' after condition")
            self.consume('THEN')
            
            # 记录THEN分支开始标签
            then_start = self.label_count
            
            # 解析 THEN 分支
            self.parse_statement()
            
            # 处理THEN分支后的分号
            if self.current_token()[0] == 'SEMICOLON':
                self.consume('SEMICOLON')
            
            # THEN分支结束后跳转到IF语句结束
            end_jump_idx = self.emit('j', '', '', "?")
            
            # 检查 ELSE
            if self.current_token()[0] != 'ELSE':
                raise SyntaxError("Expected 'ELSE' after THEN branch")
            self.consume('ELSE')
            
            # 回填条件跳转：条件为真 → 进入 THEN 分支
            for idx in true_list:
                self.backpatch(idx, then_start)
            # 回填条件跳转：条件为假 → 进入 ELSE 分支
            for idx in false_list:
                self.backpatch(idx, self.label_count)
            
            # 解析 ELSE 分支
            self.parse_statement()
            
            # 回填IF语句结束跳转
            self.backpatch(end_jump_idx, self.label_count)

        # 4. 赋值语句
        elif token[0] == 'ID':
            self.parse_assignment()

        # 5. 空语句（分号）
        elif token[0] == 'SEMICOLON':
            self.consume('SEMICOLON')
            
        else:
            if token[0] != 'EOF':
                raise SyntaxError(f"Unexpected token: {token}")

    def parse_assignment(self):
        var_name = self.consume('ID')[1]
        
        if self.current_token()[0] != 'ASSIGN':
            raise SyntaxError(f"Expected ':=', got {self.current_token()}")
        self.consume('ASSIGN')
        
        result_val = self.parse_expr()
        
        self.emit(':=', result_val, '', var_name)

    # --- 主运行逻辑 ---
    def run(self, input_file, output_file):
        try:
            with open(input_file, 'r', encoding='utf-8') as f:
                source_code = f.read()
            
            print(f"正在读取源文件: {input_file}")
            print("源代码内容：")
            print(source_code)
            print("\n" + "="*50 + "\n")
            
            self.full_tokenize(source_code)
            print("词法分析完成\n")
            
            # 开始解析
            self.parse_statement()
            
            # 在程序末尾添加一个空行（表示程序结束）
            self.emit_empty()
            
            print("\n翻译成功！生成的四元式如下：")
            for q in self.quads:
                print(q)
                
            with open(output_file, 'w', encoding='utf-8') as f:
                f.write(f"/* Source: {input_file} */\n")
                f.write(f"/* Generated at: {datetime.now()} */\n")
                f.write("="*60 + "\n")
                for q in self.quads:
                    f.write(q + "\n")
                f.write("="*60 + "\n")
                f.write(f"Total quads: {len(self.quads)}\n")
            
            print(f"\n结果已写入: {output_file}")

        except FileNotFoundError:
            print(f"错误：找不到文件 {input_file}")
        except SyntaxError as e:
            print(f"语法错误：{e}")
        except Exception as e:
            print(f"发生未知错误：{e}")
            import traceback
            traceback.print_exc()

            
if __name__ == "__main__":
    if len(sys.argv) >= 3:
        src_file = sys.argv[1]
        output_file = sys.argv[2]
    elif len(sys.argv) >= 2:
        src_file = sys.argv[1]
        output_file = "pas.med"
    else:
        src_file = input("请输入源程序文件名: ")
        if not src_file:
            src_file = "pas.dat"
        output_file = input("请输入保存文件名: ")
        if not output_file:
            output_file = "pas.med"
    compiler = Compiler()
    compiler.run(src_file, output_file)