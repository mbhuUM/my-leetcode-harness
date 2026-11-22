// contains-duplicate
// https://leetcode.com/problems/contains-duplicate/
// Pattern: Arrays & Hashing
// Started: 2026-11-22 16:29   Limit: 25 min
// Written in C++ (Michael's solution, pasted verbatim). Build: g++ -std=c++20
#include <set>
#include <vector>
using namespace std;

class Solution {
public:
    bool containsDuplicate(vector<int>& nums) {
        std::set<int> seen;
        for (int i = 0; i < nums.size(); i++) {
            if (seen.contains(nums[i])) {
                return true;
            }
            else {
                seen.insert(nums[i]);
            }
        }
        return false;
    }
};
