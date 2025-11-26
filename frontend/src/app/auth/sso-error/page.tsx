'use client';

import React from 'react';
import { useRouter } from 'next/navigation';
import { AlertCircle } from 'lucide-react';

const SSOErrorPage = () => {
  const router = useRouter();

  return (
    <div className="flex flex-col items-center justify-center min-h-screen bg-gradient-to-b from-gray-50 to-gray-100 dark:from-gray-900 dark:to-gray-800">
      <div className="max-w-md w-full p-8 bg-white dark:bg-gray-800 rounded-lg shadow-lg">
        <div className="text-center">
          <AlertCircle className="mx-auto h-16 w-16 text-red-500 mb-4" />
          <h1 className="text-3xl font-bold text-gray-900 dark:text-white mb-4">登录状态异常</h1>
          <p className="text-gray-600 dark:text-gray-300 mb-6">
            您需要先在CompareGPT中完成登录，然后通过SSO方式访问Suna应用。
          </p>
          <div className="flex flex-col gap-4">
            <a 
              href={process.env.NEXT_COMPAREGPT_CHAT_URL || 'https://localhost:9101/chat'} 
              className="inline-flex justify-center items-center px-6 py-3 border border-transparent rounded-md shadow-sm text-base font-medium text-white bg-blue-600 hover:bg-blue-700 focus:outline-none focus:ring-2 focus:ring-offset-2 focus:ring-blue-500 w-full"
            >
              返回CompareGPT登录
            </a>
            <button
              onClick={() => router.push('/')}
              className="inline-flex justify-center items-center px-6 py-3 border border-gray-300 rounded-md shadow-sm text-base font-medium text-gray-700 bg-white hover:bg-gray-50 focus:outline-none focus:ring-2 focus:ring-offset-2 focus:ring-blue-500 dark:bg-gray-700 dark:text-gray-200 dark:border-gray-600 dark:hover:bg-gray-600 w-full"
            >
              返回Suna首页
            </button>
          </div>
        </div>
      </div>
    </div>
  );
};

export default SSOErrorPage;