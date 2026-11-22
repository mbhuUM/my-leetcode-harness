"""valid-anagram
https://leetcode.com/problems/valid-anagram/
Pattern: Arrays & Hashing
Started: 2026-11-22 16:47   Limit: 25 min
"""

class Solution:
    def isAnagram(self, s: str, t: str) -> bool:
        letters = dict()
        for letter in s:
            if letter not in letters:
                letters[letter] = 1
            else:
                letters[letter] += 1
        
        for letter in t:
            if letter not in letters:
                return False
            else:
                letters[letter] -= 1

        for letter in letters:
            if letters[letter] != 0:
                return False
        return True
